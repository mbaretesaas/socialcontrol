from unittest.mock import patch

from socialcontrol.core.crypto import (
    CryptoManager,
    get_or_create_master_password,
    decrypt_config_keys,
    encrypt_config_keys
)


class TestSecurityManager:

    @patch("keyring.get_password")
    @patch("keyring.set_password")
    def test_keyring_master_password_creation(self, mock_set_pwd, mock_get_pwd, monkeypatch):
        monkeypatch.delenv("SC_MASTER_PASSWORD", raising=False)
        # Case 1: Password already exists in keyring
        mock_get_pwd.return_value = "my_existing_secret"
        pwd = get_or_create_master_password()
        assert pwd == "my_existing_secret"
        mock_set_pwd.assert_not_called()

        # Case 2: Password does not exist, should generate and set it
        mock_get_pwd.return_value = None
        pwd2 = get_or_create_master_password()
        assert len(pwd2) == 64 # 32 bytes hex token
        mock_set_pwd.assert_called_once()

    def test_encryption_decryption_roundtrip(self):
        crypto = CryptoManager("test_pwd")
        secret = "sk-proj-my-super-secret-api-key"
        
        encrypted = crypto.encrypt(secret)
        assert encrypted != secret
        assert encrypted.startswith("gAAAAA")
        
        decrypted = crypto.decrypt(encrypted)
        assert decrypted == secret

    def test_migration_of_plaintext_config(self):
        # Setup mock keyring password for consistent encryption/decryption
        def fake_get(service, user):
            return "test_master_pass" if user == "MasterPassword" else None

        with patch("keyring.get_password", side_effect=fake_get),                 patch("socialcontrol.core.crypto.get_or_create_salt", return_value=b"0123456789abcdef"):
            config = {
                "scrcpy_path": "scrcpy.exe",
                "max_size": 640,
                "gemini_api_key": "gemini-plain-text-key",
                "openai_api_key": "",
                "claude_api_key": "claude-plain-text-key",
                "deepseek_api_key": "gAAAAABalreadyencryptedkey" # should be untouched if we mock decryption success or starts with gAAAAA
            }
            
            # Encrypt keys
            encrypted_config = encrypt_config_keys(config)
            
            # scrcpy_path and max_size should remain unchanged
            assert encrypted_config["scrcpy_path"] == "scrcpy.exe"
            assert encrypted_config["max_size"] == 640
            
            # API keys that were plaintext should be encrypted (start with gAAAAA)
            assert encrypted_config["gemini_api_key"].startswith("gAAAAA")
            assert encrypted_config["claude_api_key"].startswith("gAAAAA")
            # Empty keys remain empty
            assert encrypted_config["openai_api_key"] == ""
            # Already encrypted keys should start with gAAAAA (no action taken if starts with gAAAAA)
            assert encrypted_config["deepseek_api_key"] == "gAAAAABalreadyencryptedkey"
            
            # Decrypt keys
            decrypted_config = decrypt_config_keys(encrypted_config)
            
            # Verify plaintext keys are restored
            assert decrypted_config["gemini_api_key"] == "gemini-plain-text-key"
            assert decrypted_config["claude_api_key"] == "claude-plain-text-key"
            assert decrypted_config["openai_api_key"] == ""
            # Since deepseek_api_key was fake gAAAAA key, it might fail decryption and fall back to original
            assert decrypted_config["deepseek_api_key"] == "gAAAAABalreadyencryptedkey"
