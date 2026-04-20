"""
Well-Known Endpoint Handlers.

Serves brand-neutral /.well-known/ endpoints for discovery
and offline receipt verification.
"""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter

router = APIRouter()

# Module-level state set by create_app()
_jwk_set: Dict[str, Any] = {"keys": []}
_pricing_config: Dict[str, Any] = {}
_pricing_history: List[Dict[str, Any]] = []


def configure(
    *,
    jwk_set: Dict[str, Any],
    pricing_config: Dict[str, Any],
    pricing_history: List[Dict[str, Any]] | None = None,
) -> None:
    """Configure well-known endpoint data. Called by create_app()."""
    global _jwk_set, _pricing_config, _pricing_history
    _jwk_set = jwk_set
    _pricing_config = pricing_config
    _pricing_history = pricing_history or []


@router.get("/.well-known/cognitive-receipt-keys.json")
async def keys_json() -> Dict[str, Any]:
    """Ed25519 public key(s) as JWK Set for offline receipt verification."""
    return _jwk_set


@router.get("/.well-known/cognitive-pricing.json")
async def pricing_json() -> Dict[str, Any]:
    """Current pricing configuration (public-facing)."""
    params = _pricing_config.get("params", {})
    return {
        "pricing_model_id": _pricing_config.get("model_id", "flat+token@v0"),
        "pricing_model_version": _pricing_config.get("model_version", "0.1.0"),
        "currency": params.get("currency", "USD"),
        "rates": {
            "flat_fee": params.get("flat_fee", "0"),
            "input_price_per_token": params.get("input_price_per_token", "0"),
            "output_price_per_token": params.get("output_price_per_token", "0"),
            "tool_call_price": params.get("tool_call_price", "0"),
        },
        "rounding_mode": params.get("rounding_mode", "ROUND_HALF_UP"),
        "decimal_places": params.get("decimal_places", 8),
    }


@router.get("/.well-known/cognitive-pricing-history.json")
async def pricing_history_json() -> Dict[str, Any]:
    """Append-only pricing history log for rate change transparency."""
    return {
        "history": _pricing_history,
    }


@router.get("/.well-known/cognitive-lease-policy.json")
async def lease_policy_json() -> Dict[str, Any]:
    """Lease contract policy. v0.1: leases not yet supported."""
    return {
        "leases_supported": False,
        "message": "Lease contracts will be available in v0.2.",
    }
