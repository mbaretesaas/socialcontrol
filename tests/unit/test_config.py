import pytest
from pydantic import ValidationError
from socialcontrol.core.config import AppConfig


def test_valid_default_config():
    """Case 1: Creating config with no values uses default values."""
    config = AppConfig()
    assert config.max_size == 640
    assert config.max_fps == 60
    assert config.audio_enabled is False
    assert config.keep_awake is True
    assert config.exit_timeout_ms == 60000
    assert config.gemini_enabled is True
    assert config.openai_enabled is False


def test_valid_custom_config():
    """Case 2: Custom valid values pass validation."""
    data = {
        "scrcpy_path": "my/custom/path/scrcpy",
        "max_size": 1024,
        "max_fps": 60,
        "audio_enabled": True,
        "keep_awake": False,
        "exit_timeout_ms": 30000,
        "gemini_api_key": "somekey",
    }
    config = AppConfig(**data)
    assert config.scrcpy_path == "my/custom/path/scrcpy"
    assert config.max_size == 1024
    assert config.max_fps == 60
    assert config.audio_enabled is True
    assert config.keep_awake is False
    assert config.exit_timeout_ms == 30000
    assert config.gemini_api_key == "somekey"


def test_invalid_max_size_too_small():
    """Case 3: max_size under 100 raises ValidationError."""
    with pytest.raises(ValidationError) as excinfo:
        AppConfig(max_size=99)
    assert "max_size" in str(excinfo.value)


def test_invalid_max_size_too_large():
    """Case 4: max_size over 1920 raises ValidationError."""
    with pytest.raises(ValidationError) as excinfo:
        AppConfig(max_size=1921)
    assert "max_size" in str(excinfo.value)


def test_invalid_max_fps_too_small():
    """Case 5: max_fps under 1 raises ValidationError."""
    with pytest.raises(ValidationError) as excinfo:
        AppConfig(max_fps=0)
    assert "max_fps" in str(excinfo.value)


def test_invalid_max_fps_too_large():
    """Case 6: max_fps over 120 raises ValidationError."""
    with pytest.raises(ValidationError) as excinfo:
        AppConfig(max_fps=121)
    assert "max_fps" in str(excinfo.value)


def test_invalid_exit_timeout():
    """Case 7: exit_timeout_ms under 1000 raises ValidationError."""
    with pytest.raises(ValidationError) as excinfo:
        AppConfig(exit_timeout_ms=999)
    assert "exit_timeout_ms" in str(excinfo.value)


ALLOWED_FIELD_PREFIXES = (
    "scrcpy_path", "max_size", "max_fps", "audio_enabled", "keep_awake", "exit_timeout_ms",
    "manual_devices", "rest_api_key", "prefer_web_browsers",
    "monthly_cost_accumulated", "monthly_cost_limit", "analysis_cost_limit",
)
LLM_PROVIDERS = ("gemini", "openai", "claude", "deepseek", "qwen", "minimax", "mimo",
                 "google_antigravity", "nvidia", "ollama", "copilot", "chatgpt", "manus")


def test_only_allowed_fields():
    """La configuración solo contiene campos de granja, proveedores LLM y costes (lista blanca)."""
    for field in AppConfig.model_fields:
        is_llm = any(field.startswith(p + "_") for p in LLM_PROVIDERS)
        assert field in ALLOWED_FIELD_PREFIXES or is_llm, f"campo no permitido: {field}"


def test_unknown_legacy_fields_are_ignored():
    """Un config.json antiguo con campos obsoletos se carga sin error (se ignoran)."""
    config = AppConfig(jitter_base=3.0, ip_rotation_enabled=True)
    assert not hasattr(config, "jitter_base")


def test_load_and_save_roundtrip(tmp_path):
    """Guardar y cargar config.json cifra y descifra las claves de API."""
    import json
    from socialcontrol.core.config import load_app_config, save_app_config
    path = tmp_path / "config.json"
    save_app_config(AppConfig(gemini_api_key="clave-secreta", max_fps=30), str(path))
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["gemini_api_key"].startswith("gAAAAA")
    loaded = load_app_config(str(path))
    assert loaded.gemini_api_key == "clave-secreta"
    assert loaded.max_fps == 30


def test_scrcpy_path_coercion():
    """Case 11: Non-string values in scrcpy_path are coerced to string."""
    config = AppConfig(scrcpy_path=12345)
    assert config.scrcpy_path == "12345"
