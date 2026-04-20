"""Shared assertion helpers for x402-gateway tests."""

from __future__ import annotations

from typing import Any, Dict


def assert_valid_receipt(receipt: Dict[str, Any]) -> None:
    """Assert receipt has all required fields per receipt_v1.schema.json."""
    required = {
        "receipt_id", "spec_version", "timestamp", "resource",
        "meter", "pricing", "amount", "currency", "signature",
    }
    missing = required - set(receipt.keys())
    assert not missing, f"Receipt missing required keys: {missing}"
    assert receipt["spec_version"] == "receipt-v1"
    assert isinstance(receipt["meter"], dict)
    assert isinstance(receipt["pricing"], dict)
    assert isinstance(receipt["signature"], dict)


def assert_valid_challenge(challenge: Dict[str, Any]) -> None:
    """Assert challenge has all required fields per challenge_402.schema.json."""
    required = {
        "x402_version", "payment_required", "accepts",
        "resource", "extensions",
    }
    missing = required - set(challenge.keys())
    assert not missing, f"Challenge missing required keys: {missing}"
    assert challenge["x402_version"] == "1"
    assert "cognitive_meter" in challenge["extensions"]
    cm = challenge["extensions"]["cognitive_meter"]
    assert cm["pricing_model"] == "flat+token@v0"
    assert "meter_tiers" in cm


def assert_decimal_string(value: str, decimal_places: int = 8) -> None:
    """Assert value is a valid decimal string with correct precision."""
    assert isinstance(value, str), f"Expected string, got {type(value)}"
    if "." in value:
        _integer_part, decimal_part = value.split(".")
        assert len(decimal_part) <= decimal_places, (
            f"Decimal places {len(decimal_part)} exceeds max {decimal_places}"
        )
    float(value)  # raises ValueError if not numeric
