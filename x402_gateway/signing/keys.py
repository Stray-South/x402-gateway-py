"""
Key Generation and Export Utilities.

Generates Ed25519 keypairs and exports public keys as JWK
for the /.well-known/cognitive-receipt-keys.json endpoint.
"""

from __future__ import annotations

import base64
import hashlib

from nacl.signing import SigningKey, VerifyKey


def generate_ed25519_keypair() -> "tuple[SigningKey, VerifyKey]":
    """Generate a new Ed25519 keypair.

    Returns:
        (SigningKey, VerifyKey) tuple.
    """
    signing_key = SigningKey.generate()
    return signing_key, signing_key.verify_key


def key_id_from_verify_key(verify_key: VerifyKey) -> str:
    """Derive a key_id from the Ed25519 public key.

    Format: sha256 of the raw 32-byte public key, truncated to 32 hex chars (128 bits).
    L4 FIX: Increased from 16 to 32 hex chars for better collision resistance.
    """
    digest = hashlib.sha256(bytes(verify_key)).hexdigest()
    return digest[:32]


def export_verify_key_jwk(verify_key: VerifyKey, *, key_id: str = "") -> dict:
    """Export an Ed25519 verify key as a JWK (JSON Web Key).

    Returns a dict conforming to RFC 7517 / RFC 8037 (OKP key type).
    """
    # Ed25519 public key is 32 bytes
    x_b64url = base64.urlsafe_b64encode(bytes(verify_key)).rstrip(b"=").decode("ascii")

    jwk = {
        "kty": "OKP",
        "crv": "Ed25519",
        "x": x_b64url,
        "use": "sig",
        "alg": "EdDSA",
    }
    if key_id:
        jwk["kid"] = key_id

    return jwk
