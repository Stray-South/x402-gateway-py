"""
Signing Abstraction Layer.

Provides Signer ABC with Ed25519 (default) and HMAC-SHA256 (legacy)
implementations. All signers operate on raw bytes and produce raw
signature bytes.

Signing pipeline for receipts:
1. JCS-canonicalize receipt body (exclude signature field)
2. SHA-256 hash canonical bytes -> "sha256:<hex>" prefixed string
3. Sign the prefixed hash string bytes
4. Base64-encode for storage in receipt.signature.value
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from abc import ABC, abstractmethod

from nacl.signing import SigningKey, VerifyKey
from nacl.exceptions import BadSignatureError


class Signer(ABC):
    """Abstract base class for receipt signing."""

    @abstractmethod
    def sign(self, data: bytes) -> bytes:
        """Sign data, returning raw signature bytes."""
        ...

    @abstractmethod
    def verify(self, data: bytes, signature: bytes) -> bool:
        """Verify signature over data. Returns True if valid."""
        ...

    @property
    @abstractmethod
    def algorithm(self) -> str:
        """Algorithm identifier stored in receipt.signature.algorithm."""
        ...

    @property
    @abstractmethod
    def key_id(self) -> str:
        """Key identifier stored in receipt.signature.key_id."""
        ...


def _hash_canonical(data: bytes) -> str:
    """Compute sha256:<hex> hash of canonical bytes."""
    digest = hashlib.sha256(data).hexdigest()
    return f"sha256:{digest}"


class Ed25519Signer(Signer):
    """Ed25519 signing via PyNaCl (libsodium).

    Signs over sha256:<hex> hash of the canonical form.
    """

    def __init__(self, signing_key: SigningKey, *, key_id: str = ""):
        self._signing_key = signing_key
        self._verify_key = signing_key.verify_key
        self._key_id = key_id

    def sign(self, data: bytes) -> bytes:
        hash_str = _hash_canonical(data)
        signed = self._signing_key.sign(hash_str.encode("utf-8"))
        return signed.signature  # raw 64-byte Ed25519 signature

    def verify(self, data: bytes, signature: bytes) -> bool:
        hash_str = _hash_canonical(data)
        try:
            self._verify_key.verify(hash_str.encode("utf-8"), signature)
            return True
        except BadSignatureError:
            return False

    @property
    def algorithm(self) -> str:
        return "ed25519"

    @property
    def key_id(self) -> str:
        return self._key_id

    @property
    def verify_key(self) -> VerifyKey:
        """Expose the public verify key for JWK export / offline verification."""
        return self._verify_key


class Ed25519Verifier:
    """Verify-only wrapper for Ed25519 public keys (no signing key needed)."""

    def __init__(self, verify_key: VerifyKey):
        self._verify_key = verify_key

    @property
    def algorithm(self) -> str:
        return "ed25519"

    def verify(self, data: bytes, signature: bytes) -> bool:
        hash_str = _hash_canonical(data)
        try:
            self._verify_key.verify(hash_str.encode("utf-8"), signature)
            return True
        except BadSignatureError:
            return False


class HmacSha256Signer(Signer):
    """Legacy HMAC-SHA256 signer for backward compatibility.

    Signs directly over canonical bytes (no sha256:<hex> prefix).
    """

    def __init__(self, signing_key: bytes, *, key_id: str = ""):
        self._signing_key = signing_key
        self._key_id = key_id

    def sign(self, data: bytes) -> bytes:
        return hmac.new(self._signing_key, data, hashlib.sha256).digest()

    def verify(self, data: bytes, signature: bytes) -> bool:
        expected = self.sign(data)
        return hmac.compare_digest(expected, signature)

    @property
    def algorithm(self) -> str:
        return "hmac-sha256"

    @property
    def key_id(self) -> str:
        return self._key_id
