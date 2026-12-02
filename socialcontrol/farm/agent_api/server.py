"""Lanzador del servidor de control remoto.

Uso independiente (sin la app de escritorio):
    python -m socialcontrol farm-agent                 # 0.0.0.0:8765 (solo localhost/LAN/Tailscale)
    python -m socialcontrol farm-agent --port 9000
    python -m socialcontrol farm-agent --show-key      # imprime la API key para el panel web
    python -m socialcontrol.farm.agent_api.server      # equivalente

Desde la app de escritorio se arranca en segundo plano con `RemoteServerThread`.
"""
from __future__ import annotations

import argparse
import asyncio
import socket
import sys
import threading
from typing import List, Optional

import structlog
import uvicorn

logger = structlog.get_logger(__name__)
DEFAULT_PORT = 8765


def default_port() -> int:
    """Puerto por defecto (``SC_FARM_API_PORT`` o 8765)."""
    from socialcontrol.core.env import get_env
    try:
        return int(get_env("SC_FARM_API_PORT") or DEFAULT_PORT)
    except ValueError:
        return DEFAULT_PORT


def access_urls(port: int) -> List[str]:
    from socialcontrol.farm.agent_api.security import tailscale_ipv4
    urls = [f"http://127.0.0.1:{port}/"]
    try:
        import psutil
        for name, addrs in psutil.net_if_addrs().items():
            if name.lower().startswith(("vethernet", "loopback")):
                continue
            for a in addrs:
                if a.family == socket.AF_INET and a.address.startswith(("192.168.", "10.")):
                    urls.append(f"http://{a.address}:{port}/  (LAN)")
    except Exception:  # noqa: BLE001
        pass
    urls += [f"http://{ip}:{port}/  (Tailscale / remoto)" for ip in tailscale_ipv4()]
    return urls


def _new_loop() -> asyncio.AbstractEventLoop:
    # Proactor es necesario en Windows para asyncio.create_subprocess_exec (llamadas a adb.exe)
    if sys.platform == "win32":
        return asyncio.ProactorEventLoop()
    return asyncio.new_event_loop()


class RemoteServerThread(threading.Thread):
    """Ejecuta uvicorn en un hilo propio con su propio event loop (no interfiere con qasync/PyQt)."""

    def __init__(self, host: str = "0.0.0.0", port: int = DEFAULT_PORT, api_key: Optional[str] = None):
        super().__init__(daemon=True, name="FarmAgentAPI")
        from socialcontrol.farm.agent_api.app import create_app
        self.host, self.port = host, port
        self.app = create_app(api_key=api_key)
        self.server = uvicorn.Server(uvicorn.Config(self.app, host=host, port=port, log_level="warning",
                                                    access_log=False, lifespan="off"))
        self.error: Optional[str] = None

    @property
    def api_key(self) -> str:
        return self.app.state.api_key

    def run(self) -> None:
        loop = _new_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self.server.serve())
        except (OSError, SystemExit) as e:
            self.error = f"No se pudo iniciar el servidor remoto en {self.host}:{self.port}: {e}"
            logger.error("remote_api_start_failed", err=str(e))
        finally:
            loop.close()

    def stop(self) -> None:
        self.server.should_exit = True


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="socialcontrol — agente remoto de la granja (Farm Agent)")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--show-key", action="store_true", help="muestra la API key y sale")
    parser.add_argument("--rotate-key", action="store_true", help="genera una nueva API key y sale")
    args = parser.parse_args(argv)
    if args.port is None:
        args.port = default_port()

    from socialcontrol.farm.agent_api.security import load_or_create_api_key, rotate_api_key
    if args.rotate_key:
        print(rotate_api_key())
        return 0
    key = load_or_create_api_key()
    if args.show_key:
        print(key)
        return 0

    from socialcontrol.farm.agent_api.app import create_app
    print("socialcontrol — Farm Agent - URLs de acceso:")
    for u in access_urls(args.port):
        print("  ", u)
    print("API key: ejecuta `python -m socialcontrol farm-agent --show-key` para verla.")
    loop = _new_loop()
    asyncio.set_event_loop(loop)
    server = uvicorn.Server(uvicorn.Config(create_app(api_key=key), host=args.host, port=args.port,
                                           log_level="info", lifespan="off"))
    loop.run_until_complete(server.serve())
    return 0


if __name__ == "__main__":
    sys.exit(main())
