"""Configuración compartida de pytest para socialcontrol.

- Aísla cada sesión de pruebas: ``SC_HOME``/``SC_DATA_DIR`` apuntan a carpetas
  temporales y el llavero del sistema se sustituye por uno en memoria, para no
  tocar secretos reales del operador.
- Marcadores ``farm`` y ``live``: se omiten salvo ``SC_FARM_TESTS=1`` /
  ``SC_LIVE_TESTS=1`` (tocan teléfonos reales o APIs externas).
- Fixture ``qapp`` compartido (Qt en modo ``offscreen``).
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_GATED_MARKERS = {
    "farm": ("SC_FARM_TESTS", "requiere teléfonos reales (SC_FARM_TESTS=1)"),
    "live": ("SC_LIVE_TESTS", "requiere APIs/servicios reales (SC_LIVE_TESTS=1)"),
}


def pytest_collection_modifyitems(config, items):
    for marker, (env_var, reason) in _GATED_MARKERS.items():
        if os.getenv(env_var) == "1":
            continue
        skip = pytest.mark.skip(reason=reason)
        for item in items:
            if marker in item.keywords:
                item.add_marker(skip)
    # Marcado automático por carpeta.
    for item in items:
        path = str(item.fspath).replace("\\", "/")
        for folder in ("unit", "contract", "integration", "compliance", "e2e"):
            if f"/tests/{folder}/" in path:
                item.add_marker(getattr(pytest.mark, folder))


class _MemoryKeyring:
    def __init__(self):
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service, user):
        return self.store.get((service, user))

    def set_password(self, service, user, value):
        self.store[(service, user)] = value

    def delete_password(self, service, user):
        self.store.pop((service, user), None)


@pytest.fixture(scope="session", autouse=True)
def _isolated_environment(tmp_path_factory):
    """Carpetas de usuario/datos temporales y llavero en memoria para toda la sesión."""
    import keyring

    home = tmp_path_factory.mktemp("sc_home")
    data = tmp_path_factory.mktemp("sc_data")
    mp = pytest.MonkeyPatch()
    mp.setenv("SC_HOME", str(home))
    mp.setenv("SC_DATA_DIR", str(data))
    mp.setenv("SC_CONFIG_PATH", str(home / "config.json"))
    mp.setenv("SC_DEVICE_NAMES_PATH", str(home / "device_names.json"))
    mp.delenv("SC_MASTER_PASSWORD", raising=False)
    mem = _MemoryKeyring()
    mp.setattr(keyring, "get_password", mem.get_password)
    mp.setattr(keyring, "set_password", mem.set_password)
    mp.setattr(keyring, "delete_password", mem.delete_password)
    yield
    mp.undo()


@pytest.fixture(scope="session")
def qapp():
    """Instancia única de ``QApplication`` (offscreen) compartida por las pruebas de UI."""
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app
