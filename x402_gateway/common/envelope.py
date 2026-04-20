"""
Unified Event Envelope v1.2 for x402-gateway modules.

Wraps every module response in a standard shape (timestamp, version,
errors, meta) so downstream consumers can handle output uniformly
regardless of which gateway stage produced the body.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

__all__ = ["envelope", "iso_now"]

SPEC_VERSION = "env-1.2"


def iso_now() -> str:
    """Return current UTC time in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def envelope(
    module: str,
    body: Dict[str, Any],
    *,
    ttl_ms: int = 0,
    version: str = "0.1.0",
    errors: Optional[list] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Create standardised envelope for x402-gateway module responses."""
    error_list = errors if errors is not None else []
    meta_dict = meta if meta is not None else {}

    if error_list and "degraded" not in meta_dict:
        meta_dict = dict(meta_dict)
        meta_dict["degraded"] = True

    return {
        "module": module,
        "spec_version": SPEC_VERSION,
        "version": version,
        "timestamp": iso_now(),
        "ttl_ms": int(ttl_ms),
        "body": body if body is not None else {},
        "errors": error_list,
        "meta": meta_dict,
    }
