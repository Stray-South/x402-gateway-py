"""
Error codes for x402-gateway (E1000+ range).
"""

from __future__ import annotations

from typing import Any, Dict, Optional

# ---------------------------------------------------------------------------
# x402 Gateway Error Codes
# ---------------------------------------------------------------------------
E1000 = "E1000"  # Bad request / invalid input
E1001 = "E1001"  # Schema validation failure
E1002 = "E1002"  # Pricing calculation error
E1003 = "E1003"  # Receipt signing failure
E1004 = "E1004"  # JCS canonicalization failure
E1005 = "E1005"  # OTel span extraction failure
E1006 = "E1006"  # Idempotency store unavailable (D12: fail closed -> 503)
E1007 = "E1007"  # Facilitator unavailable (D12: fail closed for exact -> 503)
E1008 = "E1008"  # Signing key unavailable (D12: fail closed -> 500)
E1009 = "E1009"  # Meter tier insufficient
E1010 = "E1010"  # Challenge generation failure
E1011 = "E1011"  # Spending cap exceeded
E1012 = "E1012"  # Price ceiling exceeded
E1013 = "E1013"  # Anomaly detected
E1014 = "E1014"  # Rate change violates 24h notice
E1015 = "E1015"  # Rate change exceeds 2x cap
E1016 = "E1016"  # Signature verification failed
E1017 = "E1017"  # Receipt verification failed

X402_ERROR_CODES = {
    E1000, E1001, E1002, E1003, E1004,
    E1005, E1006, E1007, E1008, E1009, E1010,
    E1011, E1012, E1013, E1014, E1015, E1016, E1017,
}


def make_error(
    code: str,
    module: str,
    message: str,
    field: Optional[str] = None,
    detail: Optional[Any] = None,
) -> Dict[str, Any]:
    """Create a structured error entry."""
    err: Dict[str, Any] = {
        "code": code,
        "module": module,
        "message": message,
        "field": field,
    }
    if detail is not None:
        err["detail"] = detail
    return err
