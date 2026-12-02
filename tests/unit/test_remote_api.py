import pytest
from fastapi.testclient import TestClient

from socialcontrol.farm.agent_api.app import create_app
from socialcontrol.farm.agent_api.security import FailedAuthLimiter, NetworkAllowList

KEY = "test-key-123"


class FakeDev:
    def __init__(self, client, serial):
        self.client, self.serial = client, serial

    async def tap(self, x, y):
        self.client.log.append((self.serial, "tap", x, y))
        return "", "", 0

    async def swipe(self, *a):
        self.client.log.append((self.serial, "swipe") + a)
        return "", "", 0

    async def keyevent(self, code):
        self.client.log.append((self.serial, "key", code))
        return "", "", 0

    async def shell(self, cmd):
        if cmd == "wm size":
            return "Physical size: 1080x2340\n", "", 0
        self.client.log.append((self.serial, "shell", cmd))
        return "", "", 0

    async def open_url(self, url):
        self.client.log.append((self.serial, "url", url))
        return "", "", 0

    async def type_text_fast(self, text):
        self.client.log.append((self.serial, "text", text))

    async def start_app(self, pkg):
        self.client.log.append((self.serial, "start", pkg))
        return "", "", 0

    async def run_cmd(self, args):
        self.client.log.append((self.serial, "cmd", tuple(args)))
        return "", "", 0


class FakeADB:
    adb_path = "adb"

    def __init__(self):
        self.log = []

    async def get_devices(self):
        return ["DEV1", "DEV2", "192.168.10.5:5555"]

    async def run_cmd(self, args):
        if args[:2] == ["devices", "-l"]:
            return ("List of devices attached\nDEV1 device usb:1 model:A\nDEV2 device usb:2 model:B\n"
                    "192.168.10.5:5555 device model:C\nDEV3 unauthorized usb:3\n"), "", 0
        return "", "", 0

    def get_device(self, serial):
        return FakeDev(self, serial)


@pytest.fixture
def client():
    adb = FakeADB()
    app = create_app(adb_client=adb, api_key=KEY, allow_any_network=False)
    c = TestClient(app)
    c.adb = adb
    return c


H = {"X-API-Key": KEY}


def test_health_and_dashboard_public(client):
    assert client.get("/health").json() == {"status": "ok"}
    r = client.get("/")
    assert r.status_code == 200 and "Control remoto" in r.text


def test_requires_api_key(client):
    assert client.get("/api/devices").status_code == 401
    assert client.get("/api/devices", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/api/devices", headers=H).status_code == 200


def test_list_devices_counts(client):
    data = client.get("/api/devices", headers=H).json()
    assert data["total"] == 4 and data["online"] == 3
    assert {d["transport"] for d in data["devices"]} == {"usb", "tcp"}


def test_tap_normalized_converts_to_pixels(client):
    r = client.post("/api/devices/DEV1/tap", headers=H, json={"x": 0.5, "y": 0.5, "normalized": True})
    assert r.json()["ok"] is True
    assert ("DEV1", "tap", 540, 1170) in client.adb.log


def test_offline_or_invalid_serial(client):
    assert client.post("/api/devices/DEV3/tap", headers=H, json={"x": 1, "y": 1}).status_code == 404
    assert client.post("/api/devices/bad;rm/tap", headers=H, json={"x": 1, "y": 1}).status_code in (400, 404)


def test_named_key_and_validation(client):
    assert client.post("/api/devices/DEV1/key", headers=H, json={"key": "home"}).status_code == 200
    assert ("DEV1", "key", 3) in client.adb.log
    assert client.post("/api/devices/DEV1/key", headers=H, json={"key": "explode"}).status_code == 422


def test_open_url_is_quoted_and_validated(client):
    assert client.post("/api/devices/DEV1/open-url", headers=H, json={"url": "javascript:alert(1)"}).status_code == 422
    assert client.post("/api/devices/DEV1/open-url", headers=H, json={"url": "https://a.com/x y"}).status_code == 422
    client.post("/api/devices/DEV1/open-url", headers=H, json={"url": "https://a.com/?a=1&b=2"})
    assert ("DEV1", "url", "'https://a.com/?a=1&b=2'") in client.adb.log


def test_text_rejects_control_chars(client):
    assert client.post("/api/devices/DEV1/text", headers=H, json={"text": "hola\nreboot"}).status_code == 422


def test_shell_disabled_by_default(client, monkeypatch):
    from socialcontrol.core.env import LEGACY_PREFIX
    monkeypatch.delenv("SC_FARM_ALLOW_SHELL", raising=False)
    monkeypatch.delenv(LEGACY_PREFIX + "API_ALLOW_SHELL", raising=False)
    assert client.post("/api/devices/DEV1/shell", headers=H, json={"command": "ls"}).status_code == 403


def test_broadcast_to_all_online(client):
    r = client.post("/api/broadcast", headers=H, json={"action": "key", "params": {"key": "back"}}).json()
    assert r["ok"] == 3 and r["failed"] == 0
    assert sum(1 for e in client.adb.log if e[1] == "key" and e[2] == 4) == 3


def test_broadcast_subset_reports_missing(client):
    r = client.post("/api/broadcast", headers=H,
                    json={"action": "wake", "serials": ["DEV1", "NOPE"]}).json()
    assert r["ok"] == 1 and r["missing"] == ["NOPE"]


@pytest.mark.parametrize("action,params", [
    ("tap", {"x": 10, "y": 20}),
    ("swipe", {"x1": 1, "y1": 1, "x2": 5, "y2": 5}),
    ("text", {"text": "hola"}),
    ("open_url", {"url": "https://example.com"}),
    ("start_app", {"package": "com.example.app"}),
    ("stop_app", {"package": "com.example.app"}),
])
def test_broadcast_rejects_interaction_actions(client, action, params):
    """Replicar interacciones en varios teléfonos está prohibido: solo mantenimiento."""
    r = client.post("/api/broadcast", headers=H, json={"action": action, "params": params})
    assert r.status_code == 400
    assert not any(e[1] in ("tap", "swipe", "text", "url", "start") for e in client.adb.log)


@pytest.mark.parametrize("key", ["enter", "power", 66, "menu"])
def test_broadcast_key_only_home_back(client, key):
    r = client.post("/api/broadcast", headers=H, json={"action": "key", "params": {"key": key}})
    assert r.status_code == 400


@pytest.mark.parametrize("action", ["wake", "screen_off", "reboot"])
def test_broadcast_maintenance_allowed(client, action):
    r = client.post("/api/broadcast", headers=H, json={"action": action})
    assert r.status_code == 200
    assert r.json()["ok"] == 3


def test_shell_enabled_still_guarded(client, monkeypatch):
    """Con el shell habilitado, ShellGuard sigue bloqueando comandos prohibidos."""
    monkeypatch.setenv("SC_FARM_ALLOW_SHELL", "1")

    async def guarded_shell(self, cmd, operator=False):
        from socialcontrol.farm.guard import ShellGuard
        ShellGuard.check(cmd, operator=operator)
        self.client.log.append((self.serial, "shell", cmd))
        return "", "", 0

    monkeypatch.setattr(FakeDev, "shell", guarded_shell)
    r = client.post("/api/devices/DEV1/shell", headers=H, json={"command": "settings put global http_proxy 1.2.3.4:8080"})
    assert r.status_code == 403
    r = client.post("/api/devices/DEV1/shell", headers=H, json={"command": "input tap 10 10"})
    assert r.status_code == 403
    r = client.post("/api/devices/DEV1/shell", headers=H, json={"command": "getprop ro.product.model"})
    assert r.status_code == 200


def test_legacy_env_var_fallback(monkeypatch):
    from socialcontrol.core.env import LEGACY_PREFIX, get_env
    monkeypatch.delenv("SC_FARM_API_PORT", raising=False)
    monkeypatch.setenv(LEGACY_PREFIX + "API_PORT", "9999")
    with pytest.warns(DeprecationWarning):
        assert get_env("SC_FARM_API_PORT") == "9999"
    monkeypatch.setenv("SC_FARM_API_PORT", "8000")
    assert get_env("SC_FARM_API_PORT") == "8000"


def test_network_allowlist():
    al = NetworkAllowList()
    assert al.is_allowed("127.0.0.1")
    assert al.is_allowed("192.168.100.34")
    assert al.is_allowed("100.64.12.34")      # Tailscale
    assert not al.is_allowed("8.8.8.8")
    assert NetworkAllowList(allow_any=True).is_allowed("8.8.8.8")


def test_failed_auth_limiter_blocks():
    lim = FailedAuthLimiter(max_failures=3, window_s=60, block_s=60)
    for _ in range(3):
        lim.record_failure("1.2.3.4")
    assert lim.is_blocked("1.2.3.4")
    assert not lim.is_blocked("5.6.7.8")
