import os

import tempfile


from socialcontrol.core.security.apk_verifier import APKVerifier


def test_apk_verifier_calculate_hash():
    """Verifies that APKVerifier correctly computes and compares SHA-256 file hashes."""
    # Expected SHA-256 for string: "APK Test Payload"
    test_content = b"APK Test Payload"
    expected = "65fb038185ab15c9c2c77b39bf1ce78bbc7a5dd3164175c20b6edec2923b3541"
    
    f = tempfile.NamedTemporaryFile(delete=False)
    try:
        f.write(test_content)
        f.close()
        temp_path = f.name
        
        calculated = APKVerifier.calculate_sha256(temp_path)
        assert calculated == expected
        assert APKVerifier.verify_hash(temp_path, expected)
        assert not APKVerifier.verify_hash(temp_path, "wrong_hash_string")
    finally:
        try:
            os.unlink(temp_path)
        except Exception:
            pass
