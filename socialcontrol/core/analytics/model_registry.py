import os
import json
import urllib.request
import urllib.error
import structlog
import threading
from typing import Dict, List
from pydantic import RootModel

logger = structlog.get_logger(__name__)

HARDCODED_REGISTRY = {
    "Gemini": ["gemini-1.5-flash", "gemini-1.5-pro", "gemini-2.0-flash", "gemini-2.5-flash"],
    "OpenAI": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "o1-mini"],
    "Claude": ["claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022"],
    "DeepSeek-V3": ["deepseek-chat", "deepseek-reasoner"],
    "Qwen": ["qwen-3.7", "qwen-plus"],
    "MiniMax": ["minimax-m3-free"],
    "Mimo": ["mimo-v2.5-free"],
    "GoogleAntigravity": ["gemini-3-pro"],
    "NVIDIA": ["nvidia-nemotron"],
    "Ollama": ["llama3", "mistral", "phi3"],
    "GitHubCopilot": ["copilot-free"],
    "ChatGPT": ["chatgpt-free-web"],
    "Manus": ["manus-1.6-lite"]
}

class ModelRegistrySchema(RootModel[Dict[str, List[str]]]):
    """Pydantic schema to validate the structure of the model registry."""
    pass


class ModelRegistry:
    """Manages active LLM models registry with a 4-level fallback mechanism."""

    PRIMARY_URL = os.getenv("SC_MODEL_REGISTRY_URL", "https://raw.githubusercontent.com/mbaretesaas/socialcontrol/main/config/latest_models.json")
    CDN_URL = os.getenv("SC_MODEL_REGISTRY_CDN_URL", "https://cdn.jsdelivr.net/gh/mbaretesaas/socialcontrol@main/config/latest_models.json")

    def __init__(self, cache_path: str = "latest_models.json"):
        self.cache_path = cache_path
        self.models: Dict[str, List[str]] = HARDCODED_REGISTRY.copy()
        self.is_outdated = True
        self._refresh_thread = None

    def load_registry(self):
        """Loads models registry from network URLs, cache, or hardcoded fallbacks."""
        # Level 1: Primary URL (GitHub)
        try:
            req = urllib.request.Request(self.PRIMARY_URL, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=3.0) as response:
                data = json.loads(response.read().decode('utf-8'))
                ModelRegistrySchema(data) # Pydantic validation
                self.models = data
                self.is_outdated = False
                self._save_to_cache(data)
                logger.info("model_registry_loaded_primary")
                return
        except Exception as e:
            logger.warn("model_registry_primary_failed", error=str(e))

        # Level 2: CDN Alternative URL
        try:
            req = urllib.request.Request(self.CDN_URL, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=3.0) as response:
                data = json.loads(response.read().decode('utf-8'))
                ModelRegistrySchema(data) # Pydantic validation
                self.models = data
                self.is_outdated = False
                self._save_to_cache(data)
                logger.info("model_registry_loaded_cdn")
                return
        except Exception as e:
            logger.warn("model_registry_cdn_failed", error=str(e))

        # Level 3: Local Cached latest_models.json
        if os.path.exists(self.cache_path):
            try:
                with open(self.cache_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    ModelRegistrySchema(data) # Pydantic validation
                    self.models = data
                    self.is_outdated = True # Fallback is used, mark as outdated
                    logger.info("model_registry_loaded_cache")
                    return
            except Exception as e:
                logger.error("model_registry_cache_failed", error=str(e))

        # Level 4: Hardcoded registry
        self.models = HARDCODED_REGISTRY.copy()
        self.is_outdated = True
        logger.info("model_registry_loaded_hardcoded")

    def _save_to_cache(self, data: dict):
        try:
            with open(self.cache_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
        except Exception as e:
            logger.error("model_registry_cache_write_failed", error=str(e))

    def start_background_refresh(self, interval_seconds: int = 600):
        """Spawns a background thread to update the registry periodically."""
        if self._refresh_thread is not None:
            return

        def run_loop():
            import time
            while True:
                time.sleep(interval_seconds)
                try:
                    self.load_registry()
                except Exception:
                    pass

        self._refresh_thread = threading.Thread(target=run_loop, daemon=True)
        self._refresh_thread.start()
