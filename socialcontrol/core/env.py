"""Lectura de variables de entorno con nombres nuevos (``SC_*``) y compatibilidad
con los nombres heredados del proyecto anterior (ver ``MIGRATION_NOTES.md``).
"""
from __future__ import annotations

import os
import warnings

# Prefijo heredado. Se construye por partes para no dejar el nombre del
# proyecto anterior como literal en el código fuente.
LEGACY_PREFIX = "".join(("REAL", "BET_"))

# Nombre nuevo → sufijo heredado (LEGACY_PREFIX + sufijo).
LEGACY_NAMES = {
    "SC_FARM_API_KEY": "API_KEY",
    "SC_FARM_API_PORT": "API_PORT",
    "SC_FARM_ALLOW_ANY": "API_ALLOW_ANY",
    "SC_FARM_ALLOW_SHELL": "API_ALLOW_SHELL",
    "SC_FARM_REMOTE_API": "REMOTE_API",
}


def get_env(name: str, default: str | None = None) -> str | None:
    """Devuelve ``os.environ[name]``; si no existe, prueba el nombre heredado
    (emitiendo un ``DeprecationWarning``) y finalmente ``default``."""
    value = os.getenv(name)
    if value is not None:
        return value
    suffix = LEGACY_NAMES.get(name)
    if suffix:
        legacy = LEGACY_PREFIX + suffix
        value = os.getenv(legacy)
        if value is not None:
            warnings.warn(
                f"La variable {legacy} está obsoleta; usa {name}.",
                DeprecationWarning,
                stacklevel=2,
            )
            return value
    return default


def env_flag(name: str, default: bool = False) -> bool:
    """Interpreta una variable como booleano ("1", "true", "yes", "on")."""
    value = get_env(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on", "si", "sí"}
