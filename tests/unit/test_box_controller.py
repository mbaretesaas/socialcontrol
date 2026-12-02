import sys
import types

import pytest
from unittest.mock import MagicMock

from socialcontrol.desktop.widgets.box_controller_widget import BoxControllerWidget, get_available_com_ports


@pytest.fixture
def fake_serial(monkeypatch):
    """Sustituye pyserial por un doble para no tocar puertos COM reales."""
    port = MagicMock()
    port.is_open = True
    port.in_waiting = 0
    mod = types.ModuleType("serial")
    mod.Serial = MagicMock(return_value=port)
    tools = types.ModuleType("serial.tools")
    lp = types.ModuleType("serial.tools.list_ports")
    lp.comports = lambda: [types.SimpleNamespace(device="COM4")]
    tools.list_ports = lp
    mod.tools = tools
    monkeypatch.setitem(sys.modules, "serial", mod)
    monkeypatch.setitem(sys.modules, "serial.tools", tools)
    monkeypatch.setitem(sys.modules, "serial.tools.list_ports", lp)
    return mod, port


def test_get_available_com_ports(fake_serial):
    assert get_available_com_ports() == ["COM4"]


def test_box_controller_widget_init(qapp, fake_serial):
    widget = BoxControllerWidget()
    assert widget.combo_ports.count() == 1
    assert widget.connected_com is None


def test_box_controller_toggle_connection_opens_real_port(qapp, fake_serial):
    mod, port = fake_serial
    widget = BoxControllerWidget()
    widget.toggle_connection()
    assert widget.connected_com == "COM4"
    mod.Serial.assert_called_once()
    assert mod.Serial.call_args[0][:2] == ("COM4", 115200)

    widget.toggle_connection()
    assert widget.connected_com is None
    port.close.assert_called_once()


def test_send_command_writes_crlf(qapp, fake_serial):
    _, port = fake_serial
    widget = BoxControllerWidget()
    assert widget.send_box_cmd("AT+POWER=1") is False  # sin conexión
    widget.toggle_connection()
    assert widget.send_box_cmd("AT+POWER=1") is True
    port.write.assert_called_with(b"AT+POWER=1\r\n")


def test_open_failure_reports_error(qapp, fake_serial):
    mod, _ = fake_serial
    mod.Serial.side_effect = OSError("acceso denegado")
    widget = BoxControllerWidget()
    widget.toggle_connection()
    assert widget.connected_com is None
    assert "Error" in widget.lbl_status.text()
