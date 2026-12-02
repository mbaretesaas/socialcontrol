"""FarmManager: inventario y puesta en marcha de una granja de dispositivos Android.

Soporta dispositivos conectados por USB y por red cableada (RJ45 / LAN) mediante ADB sobre TCP.
Flujo típico de puesta en marcha ("bring-up"):
  1. Lista los dispositivos USB (`adb devices -l`).
  2. Obtiene la IP de red de cada uno (eth0 → wlan0 → otras interfaces).
  3. Activa `adb tcpip 5555` y conecta `adb connect IP:5555`.
  4. Guarda la IP en `farm_devices.json` para reconectar automáticamente aunque se desenchufe el USB.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import os
import re
import socket
import time
from dataclasses import asdict, dataclass, field
from typing import Dict, Iterable, List, Optional

import structlog

logger = structlog.get_logger(__name__)

ADB_TCP_PORT = 5555
_IP_RE = re.compile(r"inet\s+(\d{1,3}(?:\.\d{1,3}){3})/(\d+)")
_TCP_SERIAL_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}:\d+$")
LAN_INTERFACES = ("eth0", "eth1", "usb0", "rndis0", "wlan0")


@dataclass
class FarmDevice:
    serial: str
    state: str                      # device | offline | unauthorized | no permissions | ...
    transport: str                  # usb | tcp
    model: str = ""
    product: str = ""
    hw_serial: str = ""             # número de serie físico (ro.serialno) para unir USB y TCP
    lan_ip: str = ""
    battery: Optional[int] = None
    alias: str = ""
    extra: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def is_tcp_serial(serial: str) -> bool:
    return bool(_TCP_SERIAL_RE.match(serial))


def parse_adb_devices_l(output: str) -> List[FarmDevice]:
    """Parsea la salida de `adb devices -l` incluyendo estados offline/unauthorized."""
    devices: List[FarmDevice] = []
    for raw in output.splitlines():
        line = raw.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial = parts[0]
        # El estado puede ser de dos palabras: "no permissions"
        state_tokens = []
        props: Dict[str, str] = {}
        for tok in parts[1:]:
            if ":" in tok:
                k, _, v = tok.partition(":")
                props[k] = v
            else:
                state_tokens.append(tok)
        state = " ".join(state_tokens) or "unknown"
        if state.startswith("no permissions"):
            state = "no permissions"
        devices.append(FarmDevice(
            serial=serial,
            state=state,
            transport="tcp" if is_tcp_serial(serial) else "usb",
            model=props.get("model", ""),
            product=props.get("product", ""),
            extra={k: v for k, v in props.items() if k not in ("model", "product")},
        ))
    return devices


def parse_ip_addr(output: str) -> Dict[str, str]:
    """Parsea `ip -4 addr` → {interfaz: ip}. Ignora loopback."""
    result: Dict[str, str] = {}
    current = None
    for line in output.splitlines():
        m_if = re.match(r"^\d+:\s+([^:@\s]+)", line)
        if m_if:
            current = m_if.group(1)
            continue
        m_ip = _IP_RE.search(line)
        if m_ip and current and current != "lo" and not m_ip.group(1).startswith("127."):
            result.setdefault(current, m_ip.group(1))
    return result


def pick_lan_ip(ifaces: Dict[str, str]) -> str:
    """Elige la IP preferida: primero interfaces cableadas (RJ45), luego Wi-Fi, luego cualquiera."""
    for name in LAN_INTERFACES:
        ip = ifaces.get(name, "")
        if ip and not ip.startswith("169.254."):
            return ip
    for name, ip in ifaces.items():
        if ip and not ip.startswith("169.254.") and not name.startswith(("rmnet", "ccmni", "dummy", "tun", "p2p")):
            return ip
    return ""


def local_scan_networks(max_prefix: int = 24) -> List[ipaddress.IPv4Network]:
    """Subredes IPv4 privadas del PC (para buscar dispositivos con ADB TCP).

    Excluye loopback, APIPA (169.254/16), Tailscale (100.64/10) y redes virtuales típicas de Hyper-V/WSL.
    Redes mayores a /24 se recortan a la /24 de la IP del PC para que el escaneo sea rápido.
    """
    nets: List[ipaddress.IPv4Network] = []
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        ips = {i[4][0] for i in infos}
    except OSError:
        ips = set()
    try:
        import psutil  # opcional
        for name, addrs in psutil.net_if_addrs().items():
            if name.lower().startswith(("vethernet", "loopback")):
                continue
            for a in addrs:
                if a.family == socket.AF_INET:
                    ips.add(a.address)
    except Exception:
        pass
    for ip in ips:
        addr = ipaddress.IPv4Address(ip)
        if addr.is_loopback or addr.is_link_local or addr in ipaddress.IPv4Network("100.64.0.0/10"):
            continue
        if not addr.is_private or addr in ipaddress.IPv4Network("172.16.0.0/12"):
            # 172.16/12 suele ser Hyper-V/WSL/Docker en Windows; se puede pasar explícitamente si se usa.
            continue
        net = ipaddress.IPv4Network(f"{ip}/{max_prefix}", strict=False)
        if net not in nets:
            nets.append(net)
    return nets


class FarmManager:
    """Inventario, bring-up USB→LAN y reconexión de una granja de dispositivos vía ADB."""

    def __init__(self, adb_client, registry_path: Optional[str] = None, names_path: Optional[str] = None):
        self.adb = adb_client
        root = self._project_root()
        self.registry_path = registry_path or os.path.join(root, "farm_devices.json")
        self.names_path = names_path or os.path.join(root, "device_names.json")

    @staticmethod
    def _project_root() -> str:
        curr = os.path.dirname(os.path.abspath(__file__))
        for _ in range(5):
            if os.path.exists(os.path.join(curr, "pyproject.toml")):
                return curr
            curr = os.path.dirname(curr)
        return os.getcwd()

    # ── Persistencia ────────────────────────────────────────────────────────
    def load_registry(self) -> Dict[str, dict]:
        try:
            with open(self.registry_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_registry(self, registry: Dict[str, dict]) -> None:
        tmp = self.registry_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(registry, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.registry_path)

    def load_aliases(self) -> Dict[str, str]:
        try:
            with open(self.names_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    # ── Inventario ──────────────────────────────────────────────────────────
    async def list_devices(self, enrich: bool = False) -> List[FarmDevice]:
        out, _, code = await self.adb.run_cmd(["devices", "-l"])
        if code != 0:
            return []
        devices = parse_adb_devices_l(out)
        aliases = self.load_aliases()
        registry = self.load_registry()
        ip_to_hw = {v.get("lan_ip"): k for k, v in registry.items() if v.get("lan_ip")}
        for d in devices:
            if d.transport == "tcp":
                d.lan_ip = d.serial.split(":")[0]
                d.hw_serial = ip_to_hw.get(d.lan_ip, "")
            else:
                d.hw_serial = d.serial
                d.lan_ip = registry.get(d.serial, {}).get("lan_ip", "")
            d.alias = aliases.get(d.serial) or aliases.get(d.hw_serial, "") or registry.get(d.hw_serial, {}).get("alias", "")
        if enrich:
            await asyncio.gather(*(self._enrich(d) for d in devices if d.state == "device"))
        return devices

    async def _enrich(self, d: FarmDevice) -> None:
        dev = self.adb.get_device(d.serial)
        try:
            out, _, code = await asyncio.wait_for(dev.shell("dumpsys battery | grep level"), timeout=5)
            m = re.search(r"level:\s*(\d+)", out or "")
            if code == 0 and m:
                d.battery = int(m.group(1))
            if not d.hw_serial:
                out, _, code = await asyncio.wait_for(dev.shell("getprop ro.serialno"), timeout=5)
                if code == 0:
                    d.hw_serial = out.strip()
        except (asyncio.TimeoutError, Exception) as e:  # noqa: BLE001 - nunca romper inventario por un equipo
            logger.warning("farm_enrich_failed", serial=d.serial, err=str(e))

    async def get_lan_ip(self, serial: str) -> str:
        dev = self.adb.get_device(serial)
        out, _, code = await dev.shell("ip -4 addr")
        if code != 0:
            return ""
        return pick_lan_ip(parse_ip_addr(out))

    # ── Conexión por red ────────────────────────────────────────────────────
    async def connect_ip(self, ip: str, port: int = ADB_TCP_PORT) -> bool:
        target = f"{ip}:{port}"
        out, err, code = await self.adb.run_cmd(["connect", target])
        text = (out + err).lower()
        ok = code == 0 and ("connected to" in text) and "failed" not in text and "cannot" not in text
        logger.info("farm_connect", target=target, ok=ok, out=(out or err).strip()[:120])
        return ok

    async def disconnect_ip(self, ip: str, port: int = ADB_TCP_PORT) -> bool:
        _, _, code = await self.adb.run_cmd(["disconnect", f"{ip}:{port}"])
        return code == 0

    async def bring_up_usb_to_lan(self, serials: Optional[Iterable[str]] = None, port: int = ADB_TCP_PORT) -> List[dict]:
        """Para cada dispositivo USB: detecta IP de red, activa tcpip y conecta por LAN."""
        devices = await self.list_devices()
        wanted = set(serials) if serials else None
        usb = [d for d in devices if d.transport == "usb" and d.state == "device" and (wanted is None or d.serial in wanted)]
        registry = self.load_registry()

        async def one(d: FarmDevice) -> dict:
            ip = await self.get_lan_ip(d.serial)
            if not ip:
                return {"serial": d.serial, "ok": False, "error": "sin IP de red (¿cable RJ45/DHCP?)"}
            _, err, code = await self.adb.run_cmd(["-s", d.serial, "tcpip", str(port)])
            if code != 0:
                return {"serial": d.serial, "ok": False, "lan_ip": ip, "error": err.strip() or "tcpip falló"}
            ok = False
            for _ in range(5):  # adbd tarda ~1-3 s en reiniciar en modo TCP
                await asyncio.sleep(1.5)
                if await self.connect_ip(ip, port):
                    ok = True
                    break
            entry = registry.setdefault(d.serial, {})
            entry.update({"lan_ip": ip, "port": port, "model": d.model, "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")})
            return {"serial": d.serial, "ok": ok, "lan_ip": ip, "error": "" if ok else "no conectó por TCP"}

        results = await asyncio.gather(*(one(d) for d in usb))
        self.save_registry(registry)
        return list(results)

    async def reconnect_known(self) -> List[dict]:
        """Reconecta por TCP todos los dispositivos guardados en farm_devices.json."""
        registry = self.load_registry()
        current = {d.serial for d in await self.list_devices() if d.state == "device"}
        jobs = []
        for hw, info in registry.items():
            ip, port = info.get("lan_ip"), int(info.get("port", ADB_TCP_PORT))
            if ip and f"{ip}:{port}" not in current:
                jobs.append((hw, ip, port))
        oks = await asyncio.gather(*(self.connect_ip(ip, port) for _, ip, port in jobs))
        return [{"hw_serial": hw, "lan_ip": ip, "ok": ok} for (hw, ip, _), ok in zip(jobs, oks)]

    @staticmethod
    async def _port_open(ip: str, port: int, timeout: float) -> bool:
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout=timeout)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:  # noqa: BLE001
                pass
            return True
        except (OSError, asyncio.TimeoutError):
            return False

    async def scan_and_connect(self, networks: Optional[Iterable[str]] = None, port: int = ADB_TCP_PORT,
                               timeout: float = 0.4, concurrency: int = 128) -> List[str]:
        """Escanea subredes buscando el puerto ADB abierto y conecta lo que encuentre.

        `networks` acepta CIDR (p. ej. "192.168.10.0/24"). Si no se indica, usa las redes privadas del PC.
        Por seguridad se limita a redes de como máximo 1024 hosts.
        """
        nets = [ipaddress.IPv4Network(n, strict=False) for n in networks] if networks else local_scan_networks()
        hosts: List[str] = []
        for net in nets:
            if net.num_addresses > 1024:
                raise ValueError(f"Red demasiado grande para escanear: {net} (máx. /22)")
            hosts.extend(str(h) for h in net.hosts())
        sem = asyncio.Semaphore(concurrency)

        async def probe(ip: str) -> Optional[str]:
            async with sem:
                return ip if await self._port_open(ip, port, timeout) else None

        found = [ip for ip in await asyncio.gather(*(probe(h) for h in hosts)) if ip]
        connected = []
        for ip in found:
            if await self.connect_ip(ip, port):
                connected.append(f"{ip}:{port}")
        logger.info("farm_scan_done", networks=[str(n) for n in nets], found=len(found), connected=len(connected))
        return connected
