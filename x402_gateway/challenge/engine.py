"""
402 Challenge Generator.

Builds the HTTP 402 response body including the
extensions.cognitive_meter canonical shape.

Schema: schemas/challenge_402.schema.json
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def build_challenge(
    resource: str,
    pricing_config: Dict[str, Any],
    *,
    recipient: str,
    accepts: Optional[List[Dict[str, str]]] = None,
    estimation: Optional[Dict[str, Any]] = None,
    max_timeout_seconds: int = 60,
) -> Dict[str, Any]:
    """Build a 402 challenge response body. Schema: challenge_402.schema.json."""
    params = pricing_config["params"]

    if accepts is None:
        accepts = [{"scheme": "exact", "network": "eip155:8453"}]

    cognitive_meter: Dict[str, Any] = {
        "pricing_model": pricing_config.get("model_id", "flat+token@v0"),
        "meter_tiers": [0, 1],
        "receipt_signed": True,
    }

    if estimation is not None:
        cognitive_meter["estimation"] = estimation

    challenge: Dict[str, Any] = {
        "x402_version": "1",
        "payment_required": {
            "amount": params["flat_fee"],
            "currency": params["currency"],
            "recipient": recipient,
        },
        "accepts": accepts,
        "resource": resource,
        "max_timeout_seconds": max_timeout_seconds,
        "extensions": {
            "cognitive_meter": cognitive_meter,
        },
    }

    return challenge
