"""Seguridad de la API remota: API key (X-API-Key), lista de redes permitidas y bloqueo anti fuerza-bruta."""
from __future__ import annotations

import ipaddress
import os
import secrets
import threading
import time
from typing import Dict, Iterable, List, Optional, Tuple

import structlog

logger = structlog.get_logger(__name__)

KEYRING_SERVICE = "socialcontrol"
KEYRING_USER = "farm_api_key"
ENV_KEY = "SC_FARM_API_KEY"

# Por defecto solo se aceptan conexiones desde: el propio PC, redes privadas (LAN) y Tailscale (100.64/10).
# Así la API no queda abierta a internet aunque alguien redirija un puerto del router por error.
DEFAULT_ALLOWED_NETWORKS = (
    "127.0.0.0/8", "::1/128",
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
    "100.64.0.0/10", "fd7a:115c:a1e0::/48",  # Tailscale IPv4 / IPv6
)


def _fallback_key_path() -> str:
    from socialcontrol.core.paths import user_home
    return str(user_home() / "farm_api_key")


def _write_key_file(path: str, key: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(key)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def load_or_create_api_key() -> str:
    """Obtiene la API key: env SC_FARM_API_KEY → keyring del SO → archivo de usuario. La crea si no existe (256 bits)."""
    from socialcontrol.core.env import get_env
    env = (get_env(ENV_KEY) or "").strip()
    if env:
        return env
    try:
        import keyring
        key = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
        if key:
            return key
        key = secrets.token_urlsafe(32)
        keyring.set_password(KEYRING_SERVICE, KEYRING_USER, key)
        logger.info("remote_api_key_created", store="keyring")
        return key
    except Exception as e:  # noqa: BLE001 - keyring puede no estar disponible
        logger.warning("keyring_unavailable", err=str(e))
    path = _fallback_key_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            key = f.read().strip()
            if key:
                return key
    except OSError:
        pass
    key = secrets.token_urlsafe(32)
    _write_key_file(path, key)
    logger.info("remote_api_key_created", store="file")
    return key


def rotate_api_key() -> str:
    """Genera una nueva API key y la persiste (invalida la anterior)."""
    key = secrets.token_urlsafe(32)
    try:
        import keyring
        keyring.set_password(KEYRING_SERVICE, KEYRING_USER, key)
        return key
    except Exception:  # noqa: BLE001
        _write_key_file(_fallback_key_path(), key)
        return key


class NetworkAllowList:
    def __init__(self, networks: Iterable[str] = DEFAULT_ALLOWED_NETWORKS, allow_any: bool = False):
        self.allow_any = allow_any
        self.networks = [ipaddress.ip_network(n, strict=False) for n in networks]

    def is_allowed(self, host: Optional[str]) -> bool:
        if self.allow_any:
            return True
        if not host:
            return False
        try:
            addr = ipaddress.ip_address(host)
        except ValueError:
            return host in ("testclient", "localhost")
        if getattr(addr, "ipv4_mapped", None):
            addr = addr.ipv4_mapped
        return any(addr in n for n in self.networks if n.version == addr.version)


class FailedAuthLimiter:
    """Bloquea temporalmente una IP tras N intentos fallidos de autenticación."""

    def __init__(self, max_failures: int = 10, window_s: float = 300.0, block_s: float = 600.0):
        self.max_failures = max_failures
        self.window_s = window_s
        self.block_s = block_s
        self._failures: Dict[str, List[float]] = {}
        self._blocked: Dict[str, float] = {}
        self._lock = threading.Lock()

    def is_blocked(self, ip: str) -> bool:
        with self._lock:
            until = self._blocked.get(ip)
            if until and until > time.monotonic():
                return True
            self._blocked.pop(ip, None)
            return False

    def record_failure(self, ip: str) -> None:
        now = time.monotonic()
        with self._lock:
            hits = [t for t in self._failures.get(ip, []) if now - t < self.window_s]
            hits.append(now)
            self._failures[ip] = hits
            if len(hits) >= self.max_failures:
                self._blocked[ip] = now + self.block_s
                self._failures.pop(ip, None)
                logger.warning("remote_api_ip_blocked", ip=ip)

    def record_success(self, ip: str) -> None:
        with self._lock:
            self._failures.pop(ip, None)


def check_api_key(provided: Optional[str], expected: str) -> bool:
    return bool(provided) and secrets.compare_digest(provided.encode(), expected.encode())


def tailscale_ipv4() -> Tuple[str, ...]:
    """IPs Tailscale (100.64/10) de este PC, para mostrar la URL de acceso remoto."""
    import socket
    found = set()
    try:
        import psutil
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family == socket.AF_INET:
                    found.add(a.address)
    except Exception:  # noqa: BLE001
        try:
            found.update(i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
        except OSError:
            pass
    ts_net = ipaddress.ip_network("100.64.0.0/10")
    return tuple(sorted(ip for ip in found if ipaddress.ip_address(ip) in ts_net))
