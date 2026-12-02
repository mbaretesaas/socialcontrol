import pytest
from cryptography.fernet import InvalidToken
from socialcontrol.core.crypto import CryptoManager


class TestCryptoManager:

    def test_encrypt_decrypt_roundtrip(self):
        """Case 1: Standard roundtrip encryption and decryption."""
        cm = CryptoManager("super_secret_pwd")
        original = "my_account_password_123"
        encrypted = cm.encrypt(original)
        assert encrypted != original
        decrypted = cm.decrypt(encrypted)
        assert decrypted == original

    def test_different_passwords_produce_different_ciphertexts(self):
        """Case 2: Distinct keys produce different ciphertexts for the same plain text."""
        cm1 = CryptoManager("pwd_one")
        cm2 = CryptoManager("pwd_two")
        plain = "same_plain_text"
        enc1 = cm1.encrypt(plain)
        enc2 = cm2.encrypt(plain)
        assert enc1 != enc2

    def test_same_password_derived_key_is_consistent(self):
        """Case 3: Re-initializing with the same password decrypts successfully."""
        cm1 = CryptoManager("same_pwd")
        original = "credentials"
        encrypted = cm1.encrypt(original)
        
        cm2 = CryptoManager("same_pwd")
        decrypted = cm2.decrypt(encrypted)
        assert decrypted == original

    def test_empty_string_encryption(self):
        """Case 4: Empty string input returns empty string."""
        cm = CryptoManager("pwd")
        assert cm.encrypt("") == ""
        assert cm.decrypt("") == ""

    def test_none_value_handling(self):
        """Case 5: None input values are handled gracefully."""
        cm = CryptoManager("pwd")
        assert cm.encrypt(None) == ""
        assert cm.decrypt(None) == ""

    def test_decryption_with_wrong_password_fails(self):
        """Case 6: Decrypting with a wrong password raises cryptography.fernet.InvalidToken."""
        cm1 = CryptoManager("password_1")
        cm2 = CryptoManager("password_2")
        encrypted = cm1.encrypt("my_secret")
        
        with pytest.raises(InvalidToken):
            cm2.decrypt(encrypted)

    def test_env_fallback_password(self):
        """Case 7: Sin contraseña explícita se usa la contraseña maestra generada."""
        cm = CryptoManager()
        original = "fallback_test"
        encrypted = cm.encrypt(original)
        decrypted = cm.decrypt(encrypted)
        assert decrypted == original

    def test_large_payload_encryption(self):
        """Case 8: Encrypting and decrypting larger values like notes or payloads."""
        cm = CryptoManager("pwd")
        original = "A" * 10000
        encrypted = cm.encrypt(original)
        decrypted = cm.decrypt(encrypted)
        assert decrypted == original


class TestNoHardcodedSecrets:

    def test_salt_is_random_per_install(self, tmp_path, monkeypatch):
        """La sal se genera aleatoriamente y se persiste (archivo de respaldo si no hay llavero)."""
        import keyring
        from socialcontrol.core import crypto
        monkeypatch.setenv("SC_HOME", str(tmp_path))
        monkeypatch.setattr(keyring, "get_password", lambda *a: None)
        def _fail(*a):
            raise RuntimeError("sin llavero")
        monkeypatch.setattr(keyring, "set_password", _fail)
        salt1 = crypto.get_or_create_salt()
        assert len(salt1) == 16
        assert (tmp_path / "salt").exists()
        assert crypto.get_or_create_salt() == salt1

    def test_master_password_generated_not_hardcoded(self, tmp_path, monkeypatch):
        """Sin llavero ni variable de entorno, se genera una contraseña aleatoria."""
        import keyring
        from socialcontrol.core import crypto
        monkeypatch.setenv("SC_HOME", str(tmp_path))
        monkeypatch.delenv("SC_MASTER_PASSWORD", raising=False)
        monkeypatch.setattr(keyring, "get_password", lambda *a: None)
        def _fail(*a):
            raise RuntimeError("sin llavero")
        monkeypatch.setattr(keyring, "set_password", _fail)
        pwd = crypto.get_or_create_master_password()
        assert len(pwd) == 64
        assert (tmp_path / "master.key").read_text(encoding="utf-8") == pwd

    def test_source_has_no_static_salt_or_default_password(self):
        import inspect
        from socialcontrol.core import crypto
        src = inspect.getsource(crypto)
        assert "static_salt" not in src
        assert "default_master" not in src
