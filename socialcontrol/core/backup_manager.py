"""Exportación/importación cifrada de la configuración local.

El ZIP contiene ``config.json.enc`` y ``device_names.json.enc`` cifrados con una
clave derivada de la contraseña elegida por el usuario y una sal aleatoria que
se guarda junto al archivo (``salt.bin``), de modo que el respaldo es portable
entre instalaciones.
"""
from __future__ import annotations

import json
import os
import secrets
import zipfile

from socialcontrol.core.config import config_file_path
from socialcontrol.core.crypto import derive_fernet
from socialcontrol.core.paths import project_root


def get_config_file_paths() -> tuple[str, str]:
    """Rutas de ``config.json`` y ``device_names.json`` activos."""
    config_path = config_file_path()
    names_path = os.getenv("SC_DEVICE_NAMES_PATH") or str(project_root() / "device_names.json")
    return config_path, names_path


class ConfigExporter:
    """Comprime y cifra ``config.json`` y ``device_names.json``."""

    def __init__(self, password: str):
        self.password = password

    def export_to_zip(self, output_zip_path: str) -> tuple[bool, str]:
        try:
            config_path, names_path = get_config_file_paths()
            config_data = b"{}"
            if os.path.exists(config_path):
                with open(config_path, "rb") as f:
                    config_data = f.read()
            names_data = b"{}"
            if os.path.exists(names_path):
                with open(names_path, "rb") as f:
                    names_data = f.read()

            salt = secrets.token_bytes(16)
            fernet = derive_fernet(self.password, salt)
            with zipfile.ZipFile(output_zip_path, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("salt.bin", salt)
                z.writestr("config.json.enc", fernet.encrypt(config_data))
                z.writestr("device_names.json.enc", fernet.encrypt(names_data))
            return True, ""
        except Exception as e:  # noqa: BLE001 - se informa al usuario
            return False, str(e)


class ConfigImporter:
    """Descifra y restaura ``config.json`` y ``device_names.json``."""

    def __init__(self, password: str):
        self.password = password

    def import_from_zip(self, input_zip_path: str) -> tuple[bool, str]:
        try:
            config_path, names_path = get_config_file_paths()
            with zipfile.ZipFile(input_zip_path, "r") as z:
                salt = z.read("salt.bin")
                enc_config = z.read("config.json.enc")
                enc_names = z.read("device_names.json.enc")

            fernet = derive_fernet(self.password, salt)
            config_data = fernet.decrypt(enc_config)
            names_data = fernet.decrypt(enc_names)

            # Validar JSON antes de sobrescribir la configuración local.
            json.loads(config_data.decode("utf-8"))
            json.loads(names_data.decode("utf-8"))

            with open(config_path, "wb") as f:
                f.write(config_data)
            with open(names_path, "wb") as f:
                f.write(names_data)
            return True, ""
        except Exception as e:  # noqa: BLE001 - se informa al usuario
            return False, str(e)
