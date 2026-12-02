import os
import tempfile
from unittest.mock import MagicMock

import pytest

from socialcontrol.core.crypto import CryptoManager
from socialcontrol.core.database import DatabaseManager


@pytest.fixture
def window(qapp):
    from socialcontrol.farm.adb_client import ADBClient
    from socialcontrol.desktop.main_window import MainWindow

    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    db = DatabaseManager(tmp.name)
    crypto = CryptoManager("test_master_pwd")
    adb = MagicMock(spec=ADBClient)
    adb.get_devices_sync.return_value = []
    win = MainWindow(db, crypto, adb)
    yield win
    win.close()
    win.deleteLater()
    try:
        os.unlink(tmp.name)
    except OSError:
        pass


def test_window_initialization(window):
    """Título y tamaño mínimo de la consola de granja."""
    assert window.windowTitle() == "socialcontrol — Consola de Granja"
    assert window.minimumSize().width() == 1024
    assert window.minimumSize().height() == 768


def test_menu_structure(window):
    """El menú solo contiene las secciones de la granja."""
    from socialcontrol.desktop.widgets.box_controller_widget import BoxControllerWidget
    from socialcontrol.desktop.widgets.device_grid import DeviceGridWidget
    from socialcontrol.desktop.widgets.flow_manager_widget import FlowManagerWidget
    from socialcontrol.desktop.widgets.inspector_widget import AndroidInspectorWidget
    from socialcontrol.desktop.widgets.remote_control_widget import RemoteControlWidget

    tabs = window.tabs
    assert tabs.count() == 5
    assert [tabs.tabText(i) for i in range(5)] == [
        "📱 Dispositivos",
        "🔍 Inspector",
        "⚡ Automatizaciones",
        "📦 Box Controller",
        "🌐 Control Remoto",
    ]
    expected = [DeviceGridWidget, AndroidInspectorWidget, FlowManagerWidget,
                BoxControllerWidget, RemoteControlWidget]
    for i, cls in enumerate(expected):
        assert isinstance(tabs.widget(i), cls)
