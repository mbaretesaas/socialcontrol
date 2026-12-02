"""Configuración de la aplicación (``config.json``) validada con pydantic.

Las claves de API se guardan cifradas en disco (ver ``core.crypto``) y se
descifran al cargar.
"""
from __future__ import annotations

import json
import logging
import os
from typing import List

from pydantic import BaseModel, Field, field_validator

from socialcontrol.core.paths import project_root

logger = logging.getLogger(__name__)


class AppConfig(BaseModel):
    scrcpy_path: str = Field(default="scrcpy")
    max_size: int = Field(default=640, ge=100, le=1920)
    max_fps: int = Field(default=60, ge=1, le=120)
    audio_enabled: bool = Field(default=False)
    keep_awake: bool = Field(default=True)
    exit_timeout_ms: int = Field(default=60000, ge=1000)

    # Proveedores LLM (visión/OCR y agentes)
    gemini_enabled: bool = Field(default=True)
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-1.5-flash")

    openai_enabled: bool = Field(default=False)
    openai_api_key: str = Field(default="")
    openai_model: str = Field(default="gpt-5.5-pro")

    claude_enabled: bool = Field(default=False)
    claude_api_key: str = Field(default="")
    claude_model: str = Field(default="claude-3-5-sonnet-20241022")

    deepseek_enabled: bool = Field(default=False)
    deepseek_api_key: str = Field(default="")
    deepseek_model: str = Field(default="deepseek-chat")

    qwen_enabled: bool = Field(default=False)
    qwen_api_key: str = Field(default="")
    qwen_model: str = Field(default="qwen-3.7")

    minimax_enabled: bool = Field(default=False)
    minimax_api_key: str = Field(default="")
    minimax_model: str = Field(default="minimax-m3-free")

    mimo_enabled: bool = Field(default=False)
    mimo_api_key: str = Field(default="")
    mimo_model: str = Field(default="mimo-v2.5-free")

    google_antigravity_enabled: bool = Field(default=False)
    google_antigravity_api_key: str = Field(default="")
    google_antigravity_model: str = Field(default="gemini-3-pro")

    nvidia_enabled: bool = Field(default=False)
    nvidia_api_key: str = Field(default="")
    nvidia_model: str = Field(default="nvidia-nemotron")

    ollama_enabled: bool = Field(default=False)
    ollama_api_key: str = Field(default="http://localhost:11434")
    ollama_model: str = Field(default="llama3")

    copilot_enabled: bool = Field(default=False)
    copilot_api_key: str = Field(default="")
    copilot_model: str = Field(default="copilot-free")

    chatgpt_enabled: bool = Field(default=False)
    chatgpt_api_key: str = Field(default="")
    chatgpt_model: str = Field(default="chatgpt-free-web")

    manus_enabled: bool = Field(default=False)
    manus_api_key: str = Field(default="")
    manus_model: str = Field(default="manus-1.6-lite")

    manual_devices: List[str] = Field(default_factory=list)
    rest_api_key: str = Field(default="")
    prefer_web_browsers: bool = Field(default=True)

    # Límites de coste de LLM
    monthly_cost_accumulated: float = Field(default=0.0, ge=0.0)
    monthly_cost_limit: float = Field(default=50.0, ge=0.0)
    analysis_cost_limit: float = Field(default=2.00, ge=0.0)

    model_config = {"extra": "ignore"}

    @field_validator("scrcpy_path", mode="before")
    @classmethod
    def check_scrcpy_path(cls, v):
        if not isinstance(v, str):
            return str(v)
        return v


def config_file_path() -> str:
    """Ruta del ``config.json`` activo (``SC_CONFIG_PATH`` o raíz del proyecto)."""
    override = os.getenv("SC_CONFIG_PATH")
    if override:
        return override
    return str(project_root() / "config.json")


def load_app_config(path: str | None = None) -> AppConfig:
    """Carga y descifra ``config.json``. Devuelve valores por defecto si no existe o es inválido."""
    from socialcontrol.core.crypto import decrypt_config_keys

    path = path or config_file_path()
    if not os.path.exists(path):
        return AppConfig()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return AppConfig(**decrypt_config_keys(data))
    except Exception as exc:  # noqa: BLE001 - configuración corrupta: usar valores por defecto
        logger.warning("No se pudo cargar %s: %s", path, exc)
        return AppConfig()


def save_app_config(config_obj: AppConfig, path: str | None = None) -> None:
    """Cifra las claves de API y guarda la configuración en disco."""
    from socialcontrol.core.crypto import encrypt_config_keys

    path = path or config_file_path()
    encrypted = encrypt_config_keys(config_obj.model_dump())
    with open(path, "w", encoding="utf-8") as f:
        json.dump(encrypted, f, indent=4, ensure_ascii=False)


# Alias de compatibilidad con el nombre histórico.
load_and_decrypt_config = load_app_config
