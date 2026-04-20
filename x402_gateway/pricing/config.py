"""
Pricing Configuration Loader.

Loads operator pricing config from YAML, converts per-1K-token
rates to per-token internally, and resolves per-model overrides.

Operator YAML uses "per 1K tokens" for human readability.
Internal computations and receipts use per-token decimal strings.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Optional

import yaml


def _validate_rate(value: str, name: str) -> Decimal:
    """Validate a rate string is a finite non-negative Decimal."""
    from decimal import InvalidOperation
    try:
        d = Decimal(value)
    except (InvalidOperation, TypeError, ValueError) as e:
        raise ValueError(f"Invalid rate {name}: {value!r} — {e}")
    if not d.is_finite():
        raise ValueError(f"Invalid rate {name}: {value!r} — must be finite")
    if d < 0:
        raise ValueError(f"Invalid rate {name}: {value!r} — must be non-negative")
    return d


def per_1k_to_per_token(per_1k: str) -> str:
    """Convert a per-1K-tokens rate to per-token.

    "3.00" per 1K -> "0.003" per token (divide by 1000).
    Returns a plain decimal string (no scientific notation).
    """
    rate = _validate_rate(per_1k, "per_1k_rate")
    return format(rate / Decimal("1000"), "f")


def load_pricing_yaml(path: str) -> Dict[str, Any]:
    """Load operator pricing config from YAML file.

    Converts per-1K-token rates to per-token internally.
    Returns a dict compatible with calculate_price().
    """
    with open(path, "r") as f:
        raw = yaml.safe_load(f)

    return _build_config_from_raw(raw)


def load_pricing_yaml_str(content: str) -> Dict[str, Any]:
    """Load operator pricing config from a YAML string."""
    raw = yaml.safe_load(content)
    return _build_config_from_raw(raw)


def _build_config_from_raw(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Build internal config dict from parsed YAML."""
    default = raw.get("default", {})
    models = raw.get("models", {})

    # Build default params (converting per-1K to per-token)
    default_params = _build_params(default, raw.get("currency", "USD"))

    # Build per-model overrides
    model_overrides: Dict[str, Dict[str, Any]] = {}
    for model_name, model_cfg in models.items():
        # Merge with defaults: model config overrides only specified fields
        merged = dict(default)
        merged.update(model_cfg)
        model_overrides[model_name] = _build_params(merged, raw.get("currency", "USD"))

    return {
        "model_id": "flat+token@v0",
        "model_version": raw.get("version", "0.1.0"),
        "description": (
            "price = flat_fee + (input_tokens * input_price_per_token) "
            "+ (output_tokens * output_price_per_token) "
            "+ (tool_calls * tool_call_price). "
            "All arithmetic in Python Decimal with ROUND_HALF_UP to 8 decimal places."
        ),
        "params": default_params,
        "model_overrides": model_overrides,
        "test_vectors": [
            {
                "input_tokens": 0,
                "output_tokens": 0,
                "tool_calls": 0,
                "expected_price": default_params["flat_fee"],
                "description": "Empty meter: price == flat_fee (mandatory edge case)",
            },
        ],
    }


def _build_params(cfg: Dict[str, Any], currency: str) -> Dict[str, Any]:
    """Build internal params dict from a config section.

    H3 FIX: Validates all rate parameters are finite non-negative decimals.
    """
    flat_fee = str(cfg.get("flat_fee", "0.01"))
    _validate_rate(flat_fee, "flat_fee")

    # Support both per-token and per-1K-token formats
    if "input_price_per_token" in cfg:
        input_rate = str(cfg["input_price_per_token"])
        _validate_rate(input_rate, "input_price_per_token")
    elif "input_price_per_1k" in cfg:
        input_rate = per_1k_to_per_token(str(cfg["input_price_per_1k"]))
    else:
        input_rate = "0"

    if "output_price_per_token" in cfg:
        output_rate = str(cfg["output_price_per_token"])
        _validate_rate(output_rate, "output_price_per_token")
    elif "output_price_per_1k" in cfg:
        output_rate = per_1k_to_per_token(str(cfg["output_price_per_1k"]))
    else:
        output_rate = "0"

    tool_rate = str(cfg.get("tool_call_price", "0"))
    _validate_rate(tool_rate, "tool_call_price")

    return {
        "flat_fee": flat_fee,
        "input_price_per_token": input_rate,
        "output_price_per_token": output_rate,
        "tool_call_price": tool_rate,
        "currency": currency,
        "rounding_mode": "ROUND_HALF_UP",
        "decimal_places": 8,
    }


def resolve_model_pricing(
    pricing_config: Dict[str, Any],
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """Resolve pricing config for a specific model.

    If model is None or not in overrides, returns default params.
    Otherwise returns model-specific params.

    Returns a pricing_config dict with the resolved params
    (same shape as the input, safe to pass to calculate_price).
    """
    if model and "model_overrides" in pricing_config:
        override = pricing_config["model_overrides"].get(model)
        if override is not None:
            resolved = dict(pricing_config)
            resolved["params"] = override
            return resolved

    return pricing_config
