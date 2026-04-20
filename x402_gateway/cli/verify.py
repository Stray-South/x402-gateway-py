"""
CLI: x402 verify <receipt.json>

Offline receipt verification:
1. Load receipt JSON
2. Load or fetch the Ed25519 verify key
3. Reconstruct JCS canonical form
4. Verify signature
5. Check receipt structure
"""

from __future__ import annotations

import base64
import json
import sys
from typing import Optional


def verify_command(receipt_path: str, key_file: Optional[str] = None) -> int:
    """Verify a receipt file. Returns exit code (0=valid, 1=invalid, 2=error)."""
    try:
        with open(receipt_path, "r") as f:
            receipt = json.load(f)
    except FileNotFoundError:
        print(f"Error: File not found: {receipt_path}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON: {e}", file=sys.stderr)
        return 2

    # Check required fields
    required = ["receipt_id", "spec_version", "timestamp", "resource",
                "meter", "pricing", "amount", "currency", "signature"]
    missing = [f for f in required if f not in receipt]
    if missing:
        print(f"INVALID: Missing required fields: {missing}")
        return 1

    sig_info = receipt.get("signature", {})
    algorithm = sig_info.get("algorithm", "")
    sig_value = sig_info.get("value", "")

    if not sig_value:
        print("INVALID: Empty signature value")
        return 1

    print(f"Receipt ID: {receipt.get('receipt_id')}")
    print(f"Spec Version: {receipt.get('spec_version')}")
    print(f"Algorithm: {algorithm}")
    print(f"Amount: {receipt.get('amount')} {receipt.get('currency')}")

    # If key file provided, verify signature
    if key_file:
        try:
            verified = _verify_with_key(receipt, key_file, algorithm)
            if verified:
                print("Signature: VALID")
                return 0
            else:
                print("Signature: INVALID")
                return 1
        except Exception as e:
            print(f"Verification error: {e}", file=sys.stderr)
            return 2
    else:
        print("Signature: PRESENT (no key provided — signature NOT verified)")
        print("Hint: Use --key-file <path> to verify the signature")
        # L1 FIX: Return 3 for "unverified" (distinct from 0=valid, 1=invalid, 2=error)
        return 3


def _verify_with_key(receipt: dict, key_file: str, algorithm: str) -> bool:
    """Verify receipt signature using a key file."""
    with open(key_file, "rb") as f:
        key_bytes = f.read()

    if algorithm == "ed25519":
        from nacl.signing import VerifyKey
        from x402_gateway.receipt.engine import verify_receipt
        from x402_gateway.signing.engine import Ed25519Verifier

        # Key file should be raw 32-byte public key
        if len(key_bytes) == 32:
            vk = VerifyKey(key_bytes)
        else:
            # Try base64-decoded
            vk = VerifyKey(base64.b64decode(key_bytes))

        verifier = Ed25519Verifier(vk)
        return verify_receipt(receipt, verifier)

    elif algorithm == "hmac-sha256":
        from x402_gateway.receipt.engine import verify_receipt
        from x402_gateway.signing.engine import HmacSha256Signer

        signer = HmacSha256Signer(key_bytes, key_id=receipt["signature"].get("key_id", ""))
        return verify_receipt(receipt, signer)

    else:
        raise ValueError(f"Unsupported algorithm: {algorithm}")
