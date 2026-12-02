"""Resolución centralizada de rutas del proyecto y del usuario.

- ``project_root()``: carpeta raíz del repositorio (donde vive ``pyproject.toml``).
- ``user_home()``: carpeta por usuario ``~/.socialcontrol`` (configurable con ``SC_HOME``).
- ``data_dir()``: carpeta de datos locales (``data/`` en la raíz, configurable con ``SC_DATA_DIR``).
"""
from __future__ import annotations

import os
from pathlib import Path

_MARKERS = ("pyproject.toml", "config.json")


def project_root() -> Path:
    """Devuelve la raíz del proyecto buscando hacia arriba desde este archivo."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if any((parent / marker).exists() for marker in _MARKERS):
            return parent
    return Path.cwd()


def user_home() -> Path:
    """Carpeta privada por usuario (sales, claves de API, claves ADB de respaldo)."""
    override = os.getenv("SC_HOME")
    path = Path(override) if override else Path.home() / ".socialcontrol"
    path.mkdir(parents=True, exist_ok=True)
    return path


def data_dir() -> Path:
    """Carpeta de datos locales (base de datos SQLite, exportaciones, etc.)."""
    override = os.getenv("SC_DATA_DIR")
    path = Path(override) if override else project_root() / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_db_path() -> str:
    """Ruta por defecto de la base de datos SQLite."""
    override = os.getenv("SC_DB_PATH")
    if override:
        return override
    return str(data_dir() / "socialcontrol.db")
