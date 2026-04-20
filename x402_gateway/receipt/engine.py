"""
Receipt Builder and Signer.

Builds receipt conforming to receipt_v1.schema.json.
Signs using JCS (RFC 8785) canonicalization over the receipt body
(excluding the signature field itself).

Supports Ed25519 (default) and HMAC-SHA256 (legacy) via the
Signer abstraction in x402_gateway.signing.

Schema: schemas/receipt_v1.schema.json
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Union

import rfc8785


def build_receipt(
    resource: str,
    meter: Dict[str, Any],
    amount: str,
    currency: str,
    pricing_model_id: str = "flat+token@v0",
    pricing_model_version: str = "0.1.0",
    payment_hash: Optional[str] = None,
) -> Dict[str, Any]:
    """Build an unsigned receipt body. Schema: receipt_v1.schema.json."""
    receipt: Dict[str, Any] = {
        "receipt_id": str(uuid.uuid4()),
        "spec_version": "receipt-v1",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "resource": resource,
        "meter": dict(meter),
        "pricing": {
            "model_id": pricing_model_id,
            "model_version": pricing_model_version,
        },
        "amount": amount,
        "currency": currency,
        "signature": {
            "algorithm": "",
            "key_id": "",
            "value": "",
        },
    }
    # M4 FIX: Bind receipt to payment proof via cryptographic hash
    if payment_hash is not None:
        receipt["payment_hash"] = payment_hash
    return receipt


def _canonicalize(receipt_body: Dict[str, Any]) -> bytes:
    """JCS-canonicalize the receipt body, excluding the signature field."""
    unsigned = {k: v for k, v in receipt_body.items() if k != "signature"}
    return rfc8785.dumps(unsigned)


def sign_receipt(
    receipt_body: Dict[str, Any],
    key_id_or_signer,
    signing_key: Optional[bytes] = None,
    algorithm: str = "hmac-sha256",
) -> Dict[str, Any]:
    """
    Sign a receipt using JCS canonicalization (RFC 8785).

    Supports two calling conventions:
    - Legacy: sign_receipt(receipt, key_id: str, signing_key: bytes, algorithm)
    - Signer: sign_receipt(receipt, signer: Signer)

    When called with a Signer instance, signing_key and algorithm are ignored.
    """
    from x402_gateway.signing.engine import Signer

    receipt = dict(receipt_body)
    canonical_bytes = _canonicalize(receipt)

    if isinstance(key_id_or_signer, Signer):
        signer = key_id_or_signer
        sig_bytes = signer.sign(canonical_bytes)
        receipt["signature"] = {
            "algorithm": signer.algorithm,
            "key_id": signer.key_id,
            "value": base64.b64encode(sig_bytes).decode("ascii"),
        }
    else:
        # Legacy HMAC-SHA256 path
        key_id = key_id_or_signer
        sig_bytes = hmac.new(signing_key, canonical_bytes, hashlib.sha256).digest()
        receipt["signature"] = {
            "algorithm": algorithm,
            "key_id": key_id,
            "value": base64.b64encode(sig_bytes).decode("ascii"),
        }

    return receipt


def verify_receipt(
    receipt_body: Dict[str, Any],
    verifier,
) -> bool:
    """
    Verify a signed receipt.

    Args:
        receipt_body: The signed receipt dict (must contain signature field).
        verifier: A Signer, Ed25519Verifier, or HmacSha256Signer instance
                  that provides a verify(data, signature) method.

    Returns:
        True if signature is valid, False otherwise.
    """
    sig_info = receipt_body.get("signature", {})
    sig_value = sig_info.get("value", "")

    if not sig_value:
        return False

    # L5 FIX: Validate algorithm matches verifier
    receipt_algo = sig_info.get("algorithm", "")
    if hasattr(verifier, "algorithm"):
        if receipt_algo and receipt_algo != verifier.algorithm:
            return False

    try:
        sig_bytes = base64.b64decode(sig_value)
    except (Exception,):
        return False

    canonical_bytes = _canonicalize(receipt_body)
    return verifier.verify(canonical_bytes, sig_bytes)
