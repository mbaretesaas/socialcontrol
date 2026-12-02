"""Cifrado de secretos locales (claves de API en ``config.json``).

- Fernet (AES-128-CBC + HMAC) con clave derivada por PBKDF2-HMAC-SHA256.
- La contraseña maestra se genera aleatoriamente en la primera ejecución y se
  guarda en el llavero del sistema operativo (servicio ``socialcontrol``).
- La sal es aleatoria por instalación y se guarda en el llavero, con respaldo en
  ``~/.socialcontrol/salt``.
- Nunca hay contraseñas ni sales fijas en el código.
"""
from __future__ import annotations

import base64
import logging
import os
import secrets
from pathlib import Path

import keyring
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from socialcontrol.core.paths import user_home

logger = logging.getLogger(__name__)

KEYRING_SERVICE = "socialcontrol"
KEYRING_USER = "MasterPassword"
KEYRING_SALT_USER = "CryptoSalt"
KDF_ITERATIONS = 390_000

API_KEY_FIELDS = (
    "gemini_api_key", "openai_api_key", "claude_api_key", "deepseek_api_key",
    "qwen_api_key", "minimax_api_key", "mimo_api_key", "google_antigravity_api_key",
    "nvidia_api_key", "copilot_api_key", "chatgpt_api_key", "manus_api_key",
    "rest_api_key",
)


def _write_private_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _keyring_get(user: str) -> str | None:
    try:
        return keyring.get_password(KEYRING_SERVICE, user)
    except Exception as exc:  # noqa: BLE001 - llavero no disponible
        logger.debug("Llavero no disponible (%s): %s", user, exc)
        return None


def _keyring_set(user: str, value: str) -> bool:
    try:
        keyring.set_password(KEYRING_SERVICE, user, value)
        return True
    except Exception as exc:  # noqa: BLE001 - llavero no disponible
        logger.debug("No se pudo guardar en el llavero (%s): %s", user, exc)
        return False


def get_or_create_master_password() -> str:
    """Obtiene la contraseña maestra (env ``SC_MASTER_PASSWORD``, llavero o archivo
    privado de respaldo). Si no existe, genera una aleatoria y la persiste."""
    env_pwd = os.getenv("SC_MASTER_PASSWORD")
    if env_pwd:
        return env_pwd

    pwd = _keyring_get(KEYRING_USER)
    if pwd:
        return pwd

    fallback = user_home() / "master.key"
    if fallback.exists():
        return fallback.read_text(encoding="utf-8").strip()

    pwd = secrets.token_hex(32)
    if not _keyring_set(KEYRING_USER, pwd):
        _write_private_file(fallback, pwd)
    return pwd


def get_or_create_salt() -> bytes:
    """Sal aleatoria por instalación (llavero, con respaldo en ``~/.socialcontrol/salt``)."""
    stored = _keyring_get(KEYRING_SALT_USER)
    if stored:
        return base64.b64decode(stored)

    salt_file = user_home() / "salt"
    if salt_file.exists():
        return base64.b64decode(salt_file.read_text(encoding="utf-8").strip())

    salt = secrets.token_bytes(16)
    encoded = base64.b64encode(salt).decode("ascii")
    if not _keyring_set(KEYRING_SALT_USER, encoded):
        _write_private_file(salt_file, encoded)
    return salt


def derive_fernet(password: str, salt: bytes, iterations: int = KDF_ITERATIONS) -> Fernet:
    """Deriva una instancia Fernet a partir de una contraseña y una sal."""
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iterations)
    key = base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))
    return Fernet(key)


class CryptoManager:
    """Cifra y descifra credenciales sensibles con Fernet."""

    def __init__(self, master_password: str | None = None, salt: bytes | None = None):
        if not master_password:
            master_password = get_or_create_master_password()
        if salt is None:
            salt = get_or_create_salt()
        self.fernet = derive_fernet(master_password, salt)

    def encrypt(self, plain_text: str | None) -> str:
        """Cifra texto plano y devuelve el token en base64."""
        if not plain_text:
            return ""
        return self.fernet.encrypt(plain_text.encode("utf-8")).decode("utf-8")

    def decrypt(self, encrypted_text: str | None) -> str:
        """Descifra un token base64 y devuelve el texto plano."""
        if not encrypted_text:
            return ""
        return self.fernet.decrypt(encrypted_text.encode("utf-8")).decode("utf-8")


def decrypt_config_keys(config: dict) -> dict:
    """Descifra en sitio las claves de API cifradas del diccionario de configuración."""
    crypto = CryptoManager()
    for field in API_KEY_FIELDS:
        val = config.get(field)
        if isinstance(val, str) and val.startswith("gAAAAA"):
            try:
                config[field] = crypto.decrypt(val)
            except Exception:  # noqa: BLE001 - token inválido: se deja tal cual
                pass
    return config


def encrypt_config_keys(config: dict) -> dict:
    """Devuelve una copia del diccionario con las claves de API en claro cifradas."""
    crypto = CryptoManager()
    config_copy = config.copy()
    for field in API_KEY_FIELDS:
        val = config_copy.get(field)
        if isinstance(val, str) and val.strip() and not val.startswith("gAAAAA"):
            config_copy[field] = crypto.encrypt(val)
    return config_copy
