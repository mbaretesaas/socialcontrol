"""CLI de socialcontrol.

Subcomandos:
    desktop      Abre la consola de granja de escritorio (PyQt6).
    farm-agent   Inicia el agente remoto de la granja sin interfaz (FastAPI + uvicorn).

Ejemplos:
    python -m socialcontrol desktop
    python -m socialcontrol farm-agent --port 8765
    python -m socialcontrol farm-agent --show-key
    python -m socialcontrol farm-agent --rotate-key
"""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from socialcontrol import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="socialcontrol", description="socialcontrol — CLI")
    parser.add_argument("--version", action="version", version=f"socialcontrol {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("desktop", help="consola de granja de escritorio (PyQt6)")

    agent = sub.add_parser("farm-agent", help="agente remoto de la granja (sin interfaz)")
    agent.add_argument("--host", default="0.0.0.0")
    agent.add_argument("--port", type=int, default=None, help="puerto (por defecto SC_FARM_API_PORT o 8765)")
    agent.add_argument("--show-key", action="store_true", help="muestra la API key y sale")
    agent.add_argument("--rotate-key", action="store_true", help="genera una nueva API key y sale")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "desktop":
        from socialcontrol.desktop.app import main as desktop_main
        return desktop_main()
    if args.command == "farm-agent":
        from socialcontrol.farm.agent_api.server import main as agent_main
        forwarded = ["--host", args.host]
        if args.port is not None:
            forwarded += ["--port", str(args.port)]
        if args.show_key:
            forwarded.append("--show-key")
        if args.rotate_key:
            forwarded.append("--rotate-key")
        return agent_main(forwarded)
    return 2


if __name__ == "__main__":
    sys.exit(main())
