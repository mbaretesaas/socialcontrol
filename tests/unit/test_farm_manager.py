import asyncio
import json

import pytest

from socialcontrol.farm.farm_manager import (FarmManager, is_tcp_serial, parse_adb_devices_l,
                                      parse_ip_addr, pick_lan_ip)

ADB_DEVICES_L = """List of devices attached
0J52719I3510012B       device usb:1-1 product:sdm660 model:Redmi_Note_7 device:lavender transport_id:3
192.168.10.21:5555     device product:sdm660 model:Redmi_Note_7 device:lavender transport_id:5
0J52719I35100309       unauthorized usb:1-2 transport_id:4
0J52719I3510037C       offline transport_id:6
ABC123                 no permissions (missing udev rules?); see [http://developer.android.com/tools/device.html]
"""

IP_ADDR = """1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536
    inet 127.0.0.1/8 scope host lo
3: wlan0: <BROADCAST,MULTICAST,UP> mtu 1500
    inet 192.168.100.50/24 brd 192.168.100.255 scope global wlan0
5: eth0: <BROADCAST,MULTICAST,UP> mtu 1500
    inet 192.168.10.21/24 brd 192.168.10.255 scope global eth0
7: rmnet_data0: <UP> mtu 1500
    inet 10.45.2.3/30 scope global rmnet_data0
"""


def test_parse_adb_devices_l_states_and_transport():
    devs = parse_adb_devices_l(ADB_DEVICES_L)
    by = {d.serial: d for d in devs}
    assert len(devs) == 5
    assert by["0J52719I3510012B"].state == "device"
    assert by["0J52719I3510012B"].transport == "usb"
    assert by["0J52719I3510012B"].model == "Redmi_Note_7"
    assert by["192.168.10.21:5555"].transport == "tcp"
    assert by["0J52719I35100309"].state == "unauthorized"
    assert by["0J52719I3510037C"].state == "offline"
    assert by["ABC123"].state == "no permissions"


def test_is_tcp_serial():
    assert is_tcp_serial("192.168.1.5:5555")
    assert not is_tcp_serial("0J52719I3510012B")
    assert not is_tcp_serial("emulator-5554")


def test_parse_ip_addr_and_prefers_ethernet():
    ifaces = parse_ip_addr(IP_ADDR)
    assert "lo" not in ifaces
    assert ifaces["eth0"] == "192.168.10.21"
    assert pick_lan_ip(ifaces) == "192.168.10.21"   # RJ45 antes que Wi-Fi


def test_pick_lan_ip_skips_apipa_and_mobile_data():
    assert pick_lan_ip({"eth0": "169.254.3.4", "wlan0": "192.168.1.9"}) == "192.168.1.9"
    assert pick_lan_ip({"rmnet_data0": "10.0.0.2"}) == ""


class FakeDevice:
    def __init__(self, serial, ip_out):
        self.serial, self.ip_out = serial, ip_out

    async def shell(self, cmd):
        if cmd.startswith("ip -4 addr"):
            return self.ip_out, "", 0
        return "", "", 0


class FakeADB:
    def __init__(self):
        self.calls = []
        self.devices_out = "List of devices attached\nUSB1 device usb:1 model:A\nUSB2 device usb:2 model:B\n"

    async def run_cmd(self, args):
        self.calls.append(args)
        if args[:2] == ["devices", "-l"]:
            return self.devices_out, "", 0
        if args[0] == "connect":
            return f"connected to {args[1]}\n", "", 0
        return "", "", 0

    def get_device(self, serial):
        ips = {"USB1": "5: eth0: <UP>\n    inet 192.168.10.11/24 scope global eth0\n", "USB2": ""}
        return FakeDevice(serial, ips.get(serial, ""))


@pytest.fixture
def farm(tmp_path, monkeypatch):
    async def no_sleep(_):
        return None
    monkeypatch.setattr("socialcontrol.farm.farm_manager.asyncio.sleep", no_sleep)
    return FarmManager(FakeADB(), registry_path=str(tmp_path / "farm.json"), names_path=str(tmp_path / "names.json"))


def test_bring_up_usb_to_lan_connects_and_persists(farm):
    results = asyncio.run(farm.bring_up_usb_to_lan())
    by = {r["serial"]: r for r in results}
    assert by["USB1"]["ok"] is True and by["USB1"]["lan_ip"] == "192.168.10.11"
    assert by["USB2"]["ok"] is False and "IP" in by["USB2"]["error"]
    assert ["-s", "USB1", "tcpip", "5555"] in farm.adb.calls
    assert ["connect", "192.168.10.11:5555"] in farm.adb.calls
    reg = json.load(open(farm.registry_path, encoding="utf-8"))
    assert reg["USB1"]["lan_ip"] == "192.168.10.11"


def test_reconnect_known_only_missing(farm):
    farm.save_registry({"USB1": {"lan_ip": "192.168.10.11", "port": 5555}})
    results = asyncio.run(farm.reconnect_known())
    assert results == [{"hw_serial": "USB1", "lan_ip": "192.168.10.11", "ok": True}]


def test_list_devices_applies_alias_and_registry_ip(farm):
    farm.save_registry({"USB1": {"lan_ip": "192.168.10.11"}})
    with open(farm.names_path, "w", encoding="utf-8") as f:
        json.dump({"USB1": "Fila1-Slot1"}, f)
    devs = {d.serial: d for d in asyncio.run(farm.list_devices())}
    assert devs["USB1"].alias == "Fila1-Slot1"
    assert devs["USB1"].lan_ip == "192.168.10.11"


def test_scan_rejects_huge_networks(farm):
    with pytest.raises(ValueError):
        asyncio.run(farm.scan_and_connect(["10.0.0.0/16"]))


def test_scan_connects_found_hosts(farm, monkeypatch):
    async def fake_open(ip, port, timeout):
        return ip in ("192.168.10.21", "192.168.10.22")
    monkeypatch.setattr(FarmManager, "_port_open", staticmethod(fake_open))
    connected = asyncio.run(farm.scan_and_connect(["192.168.10.0/27"]))
    assert connected == ["192.168.10.21:5555", "192.168.10.22:5555"]
