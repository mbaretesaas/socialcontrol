import os
import json
import pytest
import tempfile
from unittest.mock import MagicMock, patch
from socialcontrol.core.analytics.model_registry import ModelRegistry

class TestModelRegistry:

    @pytest.fixture
    def temp_cache_file(self):
        fd, path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        yield path
        if os.path.exists(path):
            os.remove(path)

    @patch("urllib.request.urlopen")
    def test_load_primary_github_success(self, mock_urlopen, temp_cache_file):
        """Case 1: Primary GitHub download succeeds and updates cache."""
        mock_data = {
            "Gemini": ["gemini-3.5-flash", "gemini-1.5-flash"],
            "OpenAI": ["gpt-4o"]
        }
        
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps(mock_data).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_response
        
        registry = ModelRegistry(cache_path=temp_cache_file)
        registry.load_registry()
        
        assert registry.models["Gemini"] == ["gemini-3.5-flash", "gemini-1.5-flash"]
        assert registry.is_outdated is False
        
        # Verify cache file was written
        with open(temp_cache_file, "r") as f:
            cached = json.load(f)
        assert cached["OpenAI"] == ["gpt-4o"]

    @patch("urllib.request.urlopen")
    def test_load_cdn_fallback_success(self, mock_urlopen, temp_cache_file):
        """Case 2: Primary GitHub fails, but CDN succeeds."""
        # 1st call (GitHub) raises URLError
        # 2nd call (CDN) returns data
        import urllib.error
        mock_response = MagicMock()
        mock_response.read.return_value = b'{"Claude": ["claude-3-5-sonnet"]}'
        mock_response.__enter__.return_value = mock_response
        
        mock_urlopen.side_effect = [
            urllib.error.URLError("GitHub down"),
            mock_response
        ]
        
        registry = ModelRegistry(cache_path=temp_cache_file)
        registry.load_registry()
        
        assert registry.models["Claude"] == ["claude-3-5-sonnet"]
        assert registry.is_outdated is False

    @patch("urllib.request.urlopen")
    def test_load_local_cache_fallback(self, mock_urlopen, temp_cache_file):
        """Case 3: GitHub and CDN fail, loads from local cache."""
        import urllib.error
        mock_urlopen.side_effect = urllib.error.URLError("Network down")
        
        # Write dummy cache file
        cached_data = {"OpenAI": ["gpt-4-cached"]}
        with open(temp_cache_file, "w") as f:
            json.dump(cached_data, f)
            
        registry = ModelRegistry(cache_path=temp_cache_file)
        registry.load_registry()
        
        assert registry.models["OpenAI"] == ["gpt-4-cached"]
        assert registry.is_outdated is True # Cache is used, so it's outdated

    @patch("urllib.request.urlopen")
    def test_load_hardcoded_fallback(self, mock_urlopen, temp_cache_file):
        """Case 4: Network and local cache are missing, loads hardcoded models."""
        import urllib.error
        mock_urlopen.side_effect = urllib.error.URLError("Network down")
        
        # Cache file does not exist
        if os.path.exists(temp_cache_file):
            os.remove(temp_cache_file)
            
        registry = ModelRegistry(cache_path=temp_cache_file)
        registry.load_registry()
        
        assert "Gemini" in registry.models
        assert "gemini-1.5-flash" in registry.models["Gemini"]
        assert registry.is_outdated is True

    @patch("urllib.request.urlopen")
    def test_invalid_json_rejection(self, mock_urlopen, temp_cache_file):
        """Case 5: Registry rejects invalid JSON format and continues fallback chain."""
        mock_response = MagicMock()
        mock_response.read.return_value = b"invalid html/json content"
        mock_urlopen.return_value.__enter__.return_value = mock_response
        
        # Write local cache to check it falls back to cache
        cached_data = {"Gemini": ["gemini-cached"]}
        with open(temp_cache_file, "w") as f:
            json.dump(cached_data, f)
            
        registry = ModelRegistry(cache_path=temp_cache_file)
        registry.load_registry()
        
        assert registry.models["Gemini"] == ["gemini-cached"]
        assert registry.is_outdated is True
