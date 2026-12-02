"""Pruebas de cumplimiento (límite duro del producto).

Garantizan que el código NO recupera capacidades prohibidas: interacción falsa,
evasión de detección, suplantación de identidad del dispositivo, rotación de
IP/proxy, ubicación simulada ni espejo de acciones entre dispositivos.
Ver ``docs/COMPLIANCE.md``.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from socialcontrol.farm.adb_client import ADBClient, AsyncDeviceController
from socialcontrol.farm.guard import ForbiddenCommandError, ShellGuard

pytestmark = pytest.mark.compliance

PACKAGE_DIR = Path(__file__).resolve().parents[2] / "socialcontrol"
# El propio módulo de la guardia contiene los patrones prohibidos (es la política).
POLICY_FILES = {PACKAGE_DIR / "farm" / "guard.py"}

REMOVED_METHODS = [
    "set_proxy", "clear_proxy", "get_proxy", "get_airplane_mode",
    "set_mock_location", "clear_mock_location",
    "provision_security_recommendations", "type_text_human_like",
]

FORBIDDEN_SOURCE_PATTERNS = [
    r"mock_location",
    r"http_proxy",
    r"set_proxy",
    r"human_like",
    r"settings\s+put\s+secure\s+android_id",
    r"rotate_ip",
    r"IPRotator",
    r"DeviceFingerprint",
    r"MirrorSync",
]


@pytest.mark.parametrize("name", REMOVED_METHODS)
def test_removed_methods_absent(name):
    assert not hasattr(AsyncDeviceController, name), f"AsyncDeviceController.{name} debe no existir"
    assert not hasattr(ADBClient, name), f"ADBClient.{name} debe no existir"


def _source_files():
    for path in PACKAGE_DIR.rglob("*"):
        if path.is_file() and path.suffix in {".py", ".html", ".js", ".json"} and path not in POLICY_FILES:
            yield path


@pytest.mark.parametrize("pattern", FORBIDDEN_SOURCE_PATTERNS)
def test_source_has_no_forbidden_capabilities(pattern):
    regex = re.compile(pattern, re.IGNORECASE)
    offenders = [
        f"{p.relative_to(PACKAGE_DIR)}:{i}"
        for p in _source_files()
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1)
        if regex.search(line)
    ]
    assert not offenders, f"Patrón prohibido '{pattern}' encontrado en: {offenders}"


def test_removed_modules_do_not_exist():
    for rel in ("farm/mirror_sync.py", "farm/cdp_client.py", "core/security/ip_rotator.py",
                "core/security/profile_manager.py", "core/orchestrator/popup_handler.py"):
        assert not (PACKAGE_DIR / rel).exists(), rel


# ── Guardia de shell ────────────────────────────────────────────────────────
FORBIDDEN_COMMANDS = [
    "settings put global http_proxy 10.0.0.1:8080",
    "settings put global global_http_proxy_host 10.0.0.1",
    "settings put secure android_id 0123456789abcdef",
    "appops set com.fake.gps android:mock_location allow",
    "appops set com.fake.gps mock_location allow",
    "setprop persist.sys.timezone UTC",
    "svc data disable",
    "svc wifi enable",
    "cmd connectivity airplane-mode enable",
    "settings put global airplane_mode_on 1",
    "am broadcast -a android.intent.action.AIRPLANE_MODE --ez state true",
    "iptables -A OUTPUT -j DROP",
    "ls; setprop ro.debuggable 1",
    "input tap 100 200",
    "input text hola",
    "input swipe 1 1 2 2",
]

BENIGN_COMMANDS = [
    "getprop ro.product.model",
    "wm size",
    "dumpsys battery | grep level",
    "settings put global stay_on_while_plugged_in 3",
    "settings put global window_animation_scale 0.0",
    "pm list packages",
    "screencap -p /sdcard/s.png",
    "am start -a android.intent.action.SEND -t text/plain",
]


@pytest.mark.parametrize("cmd", FORBIDDEN_COMMANDS)
def test_guard_blocks_forbidden(cmd):
    with pytest.raises(ForbiddenCommandError):
        ShellGuard.check(cmd)


@pytest.mark.parametrize("cmd", BENIGN_COMMANDS)
def test_guard_allows_benign(cmd):
    ShellGuard.check(cmd)


def test_guard_input_requires_operator():
    ShellGuard.check("input keyevent 3", operator=True)
    with pytest.raises(ForbiddenCommandError):
        ShellGuard.check("input keyevent 3")
    # Ni siquiera un operador puede ejecutar comandos de evasión.
    with pytest.raises(ForbiddenCommandError):
        ShellGuard.check("settings put global airplane_mode_on 1", operator=True)


@pytest.mark.asyncio
async def test_controller_shell_is_guarded():
    calls = []

    class FakeClient:
        adb_path = "adb"

        async def run_cmd(self, args):
            calls.append(args)
            return "", "", 0

    dev = AsyncDeviceController(FakeClient(), "SER")
    with pytest.raises(ForbiddenCommandError):
        await dev.shell("settings put global http_proxy 1.2.3.4:3128")
    with pytest.raises(ForbiddenCommandError):
        await dev.shell_raw("setprop", "x", "y")
    assert calls == []
    await dev.shell("getprop ro.product.model")
    assert calls


def test_provision_farm_mode_has_no_forced_display_or_browser_flags():
    import inspect
    src = inspect.getsource(AsyncDeviceController.provision_farm_mode)
    assert "wm size" not in src and "wm density" not in src
    assert "chrome-command-line" not in src


# ── Broadcast: solo mantenimiento ───────────────────────────────────────────
class _FakeDev:
    def __init__(self, serial):
        self.serial = serial

    async def keyevent(self, code):
        return "", "", 0

    async def shell(self, cmd, operator=False):
        return "", "", 0

    async def run_cmd(self, args):
        return "", "", 0


class _FakeADB:
    adb_path = "adb"

    async def get_devices(self):
        return ["A", "B"]

    async def run_cmd(self, args):
        return "", "", 0

    def get_device(self, serial):
        return _FakeDev(serial)


@pytest.fixture
def api():
    from socialcontrol.farm.agent_api.app import create_app
    return TestClient(create_app(adb_client=_FakeADB(), api_key="k", allow_any_network=False))


@pytest.mark.parametrize("action,params", [
    ("tap", {"x": 1, "y": 1}),
    ("text", {"text": "hola"}),
    ("swipe", {"x1": 1, "y1": 1, "x2": 2, "y2": 2}),
    ("open_url", {"url": "https://example.com"}),
])
def test_broadcast_rejects_interactions(api, action, params):
    r = api.post("/api/broadcast", headers={"X-API-Key": "k"}, json={"action": action, "params": params})
    assert r.status_code == 400


def test_broadcast_allows_maintenance(api):
    r = api.post("/api/broadcast", headers={"X-API-Key": "k"}, json={"action": "key", "params": {"key": "home"}})
    assert r.status_code == 200
