"""Endpoints de control de dispositivos de la granja (local y remoto)."""
from __future__ import annotations

import asyncio
import re
import shlex
from typing import Dict, List, Literal, Optional, Tuple

import structlog
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator

from socialcontrol.farm.adb_client import AsyncDeviceController
from socialcontrol.farm.guard import ForbiddenCommandError
from socialcontrol.core.env import env_flag

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api", tags=["devices"])

SERIAL_RE = re.compile(r"^[A-Za-z0-9._:\-]{1,64}$")
PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")
IPV4_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")

# Teclas con nombre → keycode Android
NAMED_KEYS = {
    "home": 3, "back": 4, "menu": 82, "recents": 187, "power": 26, "enter": 66,
    "volume_up": 24, "volume_down": 25, "wakeup": 224, "sleep": 223, "delete": 67,
}


# ── Modelos ─────────────────────────────────────────────────────────────────
class Point(BaseModel):
    x: float = Field(ge=0)
    y: float = Field(ge=0)
    normalized: bool = False  # True: x,y en 0..1 relativos a la pantalla (útil con resoluciones distintas)


class SwipeBody(BaseModel):
    x1: float = Field(ge=0)
    y1: float = Field(ge=0)
    x2: float = Field(ge=0)
    y2: float = Field(ge=0)
    duration_ms: int = Field(default=300, ge=50, le=5000)
    normalized: bool = False


class KeyBody(BaseModel):
    key: str | int

    @field_validator("key")
    @classmethod
    def valid_key(cls, v):
        if isinstance(v, int) or (isinstance(v, str) and v.isdigit()):
            code = int(v)
            if not 0 < code < 400:
                raise ValueError("keycode fuera de rango")
            return code
        if v.lower() not in NAMED_KEYS:
            raise ValueError(f"tecla desconocida; usa un keycode o {sorted(NAMED_KEYS)}")
        return NAMED_KEYS[v.lower()]


class TextBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)

    @field_validator("text")
    @classmethod
    def no_control_chars(cls, v):
        if re.search(r"[\x00-\x1f]", v):
            raise ValueError("el texto no puede contener saltos de línea ni caracteres de control")
        return v


class UrlBody(BaseModel):
    url: str = Field(max_length=2048)

    @field_validator("url")
    @classmethod
    def http_only(cls, v):
        if not re.match(r"^https?://", v, re.I):
            raise ValueError("solo se permiten URLs http(s)")
        if re.search(r"[\s\x00-\x1f]", v):
            raise ValueError("la URL no puede contener espacios ni caracteres de control")
        return v


class PackageBody(BaseModel):
    package: str

    @field_validator("package")
    @classmethod
    def valid_pkg(cls, v):
        if not PACKAGE_RE.match(v):
            raise ValueError("nombre de paquete inválido")
        return v


class ConnectBody(BaseModel):
    ip: str
    port: int = Field(default=5555, ge=1, le=65535)

    @field_validator("ip")
    @classmethod
    def valid_ip(cls, v):
        if not IPV4_RE.match(v):
            raise ValueError("IP inválida")
        return v


class ScanBody(BaseModel):
    networks: Optional[List[str]] = None  # CIDR; vacío = redes privadas del PC
    port: int = Field(default=5555, ge=1, le=65535)


class BringUpBody(BaseModel):
    serials: Optional[List[str]] = None


class ShellBody(BaseModel):
    command: str = Field(min_length=1, max_length=1000)


Action = Literal["tap", "swipe", "key", "text", "open_url", "start_app", "stop_app", "wake", "reboot", "screen_off"]

# Política de cumplimiento: el control de grupo solo admite acciones de
# MANTENIMIENTO. Replicar toques, texto o navegación en varios teléfonos a la
# vez (espejo de acciones) está prohibido; ver docs/COMPLIANCE.md.
BROADCAST_ALLOWED_ACTIONS = frozenset({"wake", "screen_off", "key", "reboot"})
BROADCAST_ALLOWED_KEYS = frozenset({NAMED_KEYS["home"], NAMED_KEYS["back"]})


class BroadcastBody(BaseModel):
    action: Action
    serials: Optional[List[str]] = None  # vacío = todos los dispositivos en línea
    params: Dict = Field(default_factory=dict)
    stagger_ms: int = Field(default=0, ge=0, le=10000)  # pausa entre dispositivos (evita picos de carga en el hub USB)


# ── Utilidades ──────────────────────────────────────────────────────────────
def _state(request: Request):
    return request.app.state


def _check_serial(serial: str) -> str:
    if not SERIAL_RE.match(serial):
        raise HTTPException(status_code=400, detail="serial inválido")
    return serial


async def _online_serials(request: Request) -> List[str]:
    return await _state(request).adb.get_devices()


async def _require_online(request: Request, serial: str) -> AsyncDeviceController:
    _check_serial(serial)
    if serial not in await _online_serials(request):
        raise HTTPException(status_code=404, detail=f"dispositivo {serial} no está en línea")
    return _state(request).adb.get_device(serial)


async def _screen_size(request: Request, serial: str) -> Tuple[int, int]:
    cache: Dict[str, Tuple[int, int]] = _state(request).screen_sizes
    if serial in cache:
        return cache[serial]
    out, _, code = await _state(request).adb.get_device(serial).shell("wm size")
    sizes = re.findall(r"(\d+)x(\d+)", out or "")
    if code != 0 or not sizes:
        raise HTTPException(status_code=502, detail="no se pudo leer la resolución")
    w, h = map(int, sizes[-1])  # "Override size" aparece al final si existe
    cache[serial] = (w, h)
    return w, h


async def _to_px(request: Request, serial: str, x: float, y: float, normalized: bool) -> Tuple[int, int]:
    if not normalized:
        return int(x), int(y)
    if x > 1 or y > 1:
        raise HTTPException(status_code=400, detail="con normalized=true x,y deben estar entre 0 y 1")
    w, h = await _screen_size(request, serial)
    return int(x * w), int(y * h)


def _result(out_err_code) -> dict:
    out, err, code = out_err_code
    return {"ok": code == 0, "output": (out or "").strip()[:2000], "error": (err or "").strip()[:500]}


async def _do_action(request: Request, serial: str, action: str, params: Dict) -> dict:
    dev = request.app.state.adb.get_device(serial)
    if action == "tap":
        p = Point(**params)
        x, y = await _to_px(request, serial, p.x, p.y, p.normalized)
        return _result(await dev.tap(x, y))
    if action == "swipe":
        s = SwipeBody(**params)
        x1, y1 = await _to_px(request, serial, s.x1, s.y1, s.normalized)
        x2, y2 = await _to_px(request, serial, s.x2, s.y2, s.normalized)
        return _result(await dev.swipe(x1, y1, x2, y2, s.duration_ms))
    if action == "key":
        return _result(await dev.keyevent(KeyBody(**params).key))
    if action == "text":
        await dev.type_text_fast(TextBody(**params).text)
        return {"ok": True}
    if action == "open_url":
        # adb shell re-interpreta los argumentos en el sh del teléfono: se cita para evitar inyección (;, &, |)
        return _result(await dev.open_url(shlex.quote(UrlBody(**params).url)))
    if action == "start_app":
        return _result(await dev.start_app(PackageBody(**params).package))
    if action == "stop_app":
        return _result(await dev.stop_app(PackageBody(**params).package))
    if action == "wake":
        await dev.keyevent(224)
        return _result(await dev.shell("wm dismiss-keyguard"))
    if action == "screen_off":
        return _result(await dev.keyevent(223))
    if action == "reboot":
        return _result(await dev.run_cmd(["reboot"]))
    raise HTTPException(status_code=400, detail="acción desconocida")


# ── Inventario y conexión ───────────────────────────────────────────────────
@router.get("/devices")
async def list_devices(request: Request, enrich: bool = False):
    devices = await _state(request).farm.list_devices(enrich=enrich)
    online = sum(1 for d in devices if d.state == "device")
    return {"total": len(devices), "online": online, "devices": [d.to_dict() for d in devices]}


@router.post("/devices/connect")
async def connect_device(request: Request, body: ConnectBody):
    ok = await _state(request).farm.connect_ip(body.ip, body.port)
    return {"ok": ok, "target": f"{body.ip}:{body.port}"}


@router.post("/devices/disconnect")
async def disconnect_device(request: Request, body: ConnectBody):
    return {"ok": await _state(request).farm.disconnect_ip(body.ip, body.port)}


@router.post("/devices/scan")
async def scan_network(request: Request, body: ScanBody):
    try:
        connected = await _state(request).farm.scan_and_connect(body.networks, body.port)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"connected": connected, "count": len(connected)}


@router.post("/devices/bringup")
async def bring_up(request: Request, body: BringUpBody):
    if body.serials:
        for s in body.serials:
            _check_serial(s)
    results = await _state(request).farm.bring_up_usb_to_lan(body.serials)
    return {"results": results, "ok": sum(1 for r in results if r.get("ok"))}


@router.post("/devices/reconnect")
async def reconnect(request: Request):
    return {"results": await _state(request).farm.reconnect_known()}


@router.post("/adb/restart")
async def restart_adb(request: Request):
    adb = _state(request).adb
    await adb.run_cmd(["kill-server"])
    out, err, code = await adb.run_cmd(["start-server"])
    await _state(request).farm.reconnect_known()
    return {"ok": code == 0}


# ── Control por dispositivo ─────────────────────────────────────────────────
@router.get("/devices/{serial}/screenshot")
async def screenshot(request: Request, serial: str, width: int = 360, quality: int = 60):
    """Captura en JPEG reducido (ligero para conexiones remotas). width=0 → PNG original."""
    await _require_online(request, serial)
    proc = await asyncio.create_subprocess_exec(
        _state(request).adb.adb_path, "-s", serial, "exec-out", "screencap", "-p",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        png, _ = await asyncio.wait_for(proc.communicate(), timeout=10)
    except asyncio.TimeoutError:
        proc.kill()
        raise HTTPException(status_code=504, detail="timeout capturando pantalla")
    if not png.startswith(b"\x89PNG"):
        raise HTTPException(status_code=502, detail="captura inválida (¿pantalla bloqueada/protegida?)")
    if width <= 0:
        return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})
    width = max(120, min(width, 1440))
    quality = max(20, min(quality, 95))

    def encode() -> bytes:
        import cv2
        import numpy as np
        img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
        h, w = img.shape[:2]
        _state(request).screen_sizes.setdefault(serial, (w, h))
        if w > width:
            img = cv2.resize(img, (width, int(h * width / w)), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
        return buf.tobytes() if ok else png

    data = await asyncio.to_thread(encode)
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/devices/{serial}/info")
async def device_info(request: Request, serial: str):
    dev = await _require_online(request, serial)
    props = {}
    for key, prop in (("model", "ro.product.model"), ("brand", "ro.product.brand"),
                      ("android", "ro.build.version.release"), ("hw_serial", "ro.serialno")):
        out, _, _ = await dev.shell(f"getprop {prop}")
        props[key] = out.strip()
    w, h = await _screen_size(request, serial)
    props["screen"] = f"{w}x{h}"
    props["lan_ip"] = await _state(request).farm.get_lan_ip(serial)
    out, _, _ = await dev.shell("dumpsys battery | grep level")
    m = re.search(r"(\d+)", out or "")
    props["battery"] = int(m.group(1)) if m else None
    return props


@router.post("/devices/{serial}/tap")
async def tap(request: Request, serial: str, body: Point):
    await _require_online(request, serial)
    return await _do_action(request, serial, "tap", body.model_dump())


@router.post("/devices/{serial}/swipe")
async def swipe(request: Request, serial: str, body: SwipeBody):
    await _require_online(request, serial)
    return await _do_action(request, serial, "swipe", body.model_dump())


@router.post("/devices/{serial}/key")
async def key(request: Request, serial: str, body: KeyBody):
    await _require_online(request, serial)
    return await _do_action(request, serial, "key", body.model_dump())


@router.post("/devices/{serial}/text")
async def text(request: Request, serial: str, body: TextBody):
    await _require_online(request, serial)
    return await _do_action(request, serial, "text", body.model_dump())


@router.post("/devices/{serial}/open-url")
async def open_url(request: Request, serial: str, body: UrlBody):
    await _require_online(request, serial)
    return await _do_action(request, serial, "open_url", body.model_dump())


@router.post("/devices/{serial}/start-app")
async def start_app(request: Request, serial: str, body: PackageBody):
    await _require_online(request, serial)
    return await _do_action(request, serial, "start_app", body.model_dump())


@router.post("/devices/{serial}/stop-app")
async def stop_app(request: Request, serial: str, body: PackageBody):
    await _require_online(request, serial)
    return await _do_action(request, serial, "stop_app", body.model_dump())


@router.post("/devices/{serial}/reboot")
async def reboot(request: Request, serial: str):
    await _require_online(request, serial)
    return await _do_action(request, serial, "reboot", {})


@router.post("/devices/{serial}/shell")
async def shell(request: Request, serial: str, body: ShellBody):
    """Comando shell arbitrario. Deshabilitado salvo SC_FARM_ALLOW_SHELL=1.

    Aun habilitado, ``ShellGuard`` rechaza los comandos prohibidos por la política
    de cumplimiento (proxies, modo avión, mock location, setprop, input...).
    """
    if not env_flag("SC_FARM_ALLOW_SHELL"):
        raise HTTPException(status_code=403, detail="shell remoto deshabilitado (SC_FARM_ALLOW_SHELL=1 para habilitar)")
    dev = await _require_online(request, serial)
    logger.warning("remote_shell", serial=serial, command=body.command[:200], client=request.client.host if request.client else "")
    try:
        return _result(await dev.shell(body.command))
    except ForbiddenCommandError as e:
        raise HTTPException(status_code=403, detail=str(e))


# ── Control de grupo ────────────────────────────────────────────────────────
def _validate_broadcast(body: BroadcastBody) -> None:
    if body.action not in BROADCAST_ALLOWED_ACTIONS:
        raise HTTPException(
            status_code=400,
            detail=(f"la acción '{body.action}' no está permitida en broadcast; "
                    f"solo mantenimiento: {sorted(BROADCAST_ALLOWED_ACTIONS)}"),
        )
    if body.action == "key":
        try:
            code = KeyBody(**body.params).key
        except Exception:
            raise HTTPException(status_code=400, detail="tecla inválida")
        if code not in BROADCAST_ALLOWED_KEYS:
            raise HTTPException(status_code=400, detail="en broadcast solo se permiten las teclas home y back")


@router.post("/broadcast")
async def broadcast(request: Request, body: BroadcastBody):
    """Ejecuta una acción de MANTENIMIENTO en varios dispositivos (Group Control).

    Solo se admiten: ``wake``, ``screen_off``, ``reboot`` y ``key`` con
    ``home``/``back``. Toques, gestos, texto, URLs o apps devuelven 400.
    """
    _validate_broadcast(body)
    online = await _online_serials(request)
    if body.serials:
        targets = [_check_serial(s) for s in body.serials if s in online]
        missing = [s for s in body.serials if s not in online]
    else:
        targets, missing = online, []
    if not targets:
        raise HTTPException(status_code=404, detail="ningún dispositivo destino en línea")

    async def run(i: int, serial: str) -> Tuple[str, dict]:
        if body.stagger_ms:
            await asyncio.sleep(i * body.stagger_ms / 1000)
        try:
            return serial, await _do_action(request, serial, body.action, body.params)
        except HTTPException as e:
            return serial, {"ok": False, "error": e.detail}
        except Exception as e:  # noqa: BLE001 - un equipo con error no debe frenar al resto
            return serial, {"ok": False, "error": str(e)[:300]}

    results = dict(await asyncio.gather(*(run(i, s) for i, s in enumerate(targets))))
    return {
        "action": body.action,
        "ok": sum(1 for r in results.values() if r.get("ok")),
        "failed": sum(1 for r in results.values() if not r.get("ok")),
        "missing": missing,
        "results": results,
    }
