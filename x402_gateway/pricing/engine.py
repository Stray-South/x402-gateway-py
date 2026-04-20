"""
Pricing Calculator: flat+token@v0.

Algorithm (from D13, LOCKED):
  price = flat_fee
        + (input_tokens * input_price_per_token)
        + (output_tokens * output_price_per_token)
        + (tool_calls * tool_call_price)

All arithmetic uses Python Decimal with ROUND_HALF_UP to 8 decimal places.

Schema: schemas/pricing_flat_token_v0.schema.json
"""

from __future__ import annotations

from typing import Any, Dict


def _safe_decimal(value: str, name: str) -> "Decimal":
    """Convert a string to Decimal with validation against NaN/Infinity/negative."""
    from decimal import Decimal, InvalidOperation

    try:
        d = Decimal(value)
    except (InvalidOperation, TypeError, ValueError) as e:
        raise ValueError(f"Invalid {name}: {value!r} — {e}")
    if not d.is_finite():
        raise ValueError(f"Invalid {name}: {value!r} — must be a finite number")
    if d < 0:
        raise ValueError(f"Invalid {name}: {value!r} — must be non-negative")
    return d


def calculate_price(
    meter: Dict[str, Any],
    pricing_config: Dict[str, Any],
) -> str:
    """
    Calculate price as a decimal string.

    Args:
        meter: Meter dict with input_tokens, output_tokens, tool_calls.
        pricing_config: Config dict conforming to pricing_flat_token_v0.schema.json.

    Returns:
        Decimal string rounded ROUND_HALF_UP to 8 decimal places.

    Raises:
        ValueError: If pricing parameters are invalid (NaN, Infinity, negative).
        KeyError: If required pricing config keys are missing.
    """
    from decimal import Decimal, ROUND_HALF_UP

    params = pricing_config["params"]
    quantize_to = Decimal("0." + "0" * params.get("decimal_places", 8))

    flat_fee = _safe_decimal(params["flat_fee"], "flat_fee")
    input_rate = _safe_decimal(params["input_price_per_token"], "input_price_per_token")
    output_rate = _safe_decimal(params["output_price_per_token"], "output_price_per_token")
    tool_rate = _safe_decimal(params["tool_call_price"], "tool_call_price")

    # M8/M6 FIX: Ensure token counts are non-negative integers
    input_tokens = max(0, int(meter.get("input_tokens", 0)))
    output_tokens = max(0, int(meter.get("output_tokens", 0)))
    tool_calls = max(0, int(meter.get("tool_calls", 0)))

    price = (
        flat_fee
        + input_rate * input_tokens
        + output_rate * output_tokens
        + tool_rate * tool_calls
    )

    result = price.quantize(quantize_to, rounding=ROUND_HALF_UP)
    # Normalize to fixed-point string (avoid scientific notation like "0E-8")
    return format(result, "f")
