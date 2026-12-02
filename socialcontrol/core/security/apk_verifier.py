import hashlib
import os
import re
import httpx
import structlog

logger = structlog.get_logger(__name__)


class APKVerifier:
    """Verifies downloaded APK files cryptographically against SHA-256 checksums."""

    @staticmethod
    def calculate_sha256(file_path: str) -> str:
        """Calculates the SHA-256 hash of a file using buffered reading."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")
            
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            # Read in 64KB chunks to optimize memory usage
            for byte_block in iter(lambda: f.read(65536), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    @classmethod
    def verify_hash(cls, file_path: str, expected_sha256: str) -> bool:
        """Compares calculated hash of a file with an expected SHA-256 string."""
        try:
            calculated = cls.calculate_sha256(file_path)
            match = calculated.lower() == expected_sha256.strip().lower()
            if not match:
                logger.error("sha256_mismatch", path=file_path, calculated=calculated, expected=expected_sha256)
            return match
        except Exception as e:
            logger.error("hash_verification_failed", path=file_path, err=str(e))
            return False

    @classmethod
    async def fetch_expected_hash(cls, hash_url: str) -> str:
        """Fetches the expected SHA-256 hash from a remote URL."""
        logger.info("fetching_remote_hash", url=hash_url)
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(hash_url)
            if resp.status_code == 200:
                text = resp.text.strip()
                # Extract first 64-character hex sequence (SHA-256 pattern)
                match = re.search(r"([a-fA-F0-9]{64})", text)
                if match:
                    return match.group(1)
                return text
            raise RuntimeError(f"HTTP error {resp.status_code} fetching hash from {hash_url}")

    @classmethod
    async def download_and_verify(cls, apk_url: str, hash_url: str, output_path: str) -> bool:
        """Downloads APK and verifies its integrity against the hash URL."""
        try:
            expected_hash = await cls.fetch_expected_hash(hash_url)
            
            logger.info("downloading_apk", url=apk_url, output=output_path)
            async with httpx.AsyncClient(timeout=60.0) as client:
                async with client.stream("GET", apk_url) as response:
                    if response.status_code != 200:
                        raise RuntimeError(f"HTTP error {response.status_code} downloading APK")
                        
                    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
                    with open(output_path, "wb") as f:
                        async for chunk in response.aiter_bytes(chunk_size=65536):
                            f.write(chunk)
                            
            # Verify SHA-256
            return cls.verify_hash(output_path, expected_hash)
        except Exception as e:
            logger.error("download_and_verify_failed", url=apk_url, err=str(e))
            if os.path.exists(output_path):
                try:
                    os.unlink(output_path)
                except Exception:
                    pass
            return False
