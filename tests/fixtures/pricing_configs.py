"""Pricing config fixtures for flat+token@v0 tests."""

DEFAULT_PRICING_CONFIG = {
    "model_id": "flat+token@v0",
    "model_version": "0.1.0",
    "description": (
        "price = flat_fee + (input_tokens * input_price_per_token) "
        "+ (output_tokens * output_price_per_token) "
        "+ (tool_calls * tool_call_price). "
        "All arithmetic in Python Decimal with ROUND_HALF_UP to 8 decimal places."
    ),
    "params": {
        "flat_fee": "0.01",
        "input_price_per_token": "0.000003",
        "output_price_per_token": "0.000015",
        "tool_call_price": "0.005",
        "currency": "USD",
        "rounding_mode": "ROUND_HALF_UP",
        "decimal_places": 8,
    },
    "test_vectors": [
        {
            "input_tokens": 0,
            "output_tokens": 0,
            "tool_calls": 0,
            "expected_price": "0.01000000",
            "description": "Empty meter: price == flat_fee (mandatory edge case)",
        },
        {
            "input_tokens": 1000,
            "output_tokens": 500,
            "tool_calls": 2,
            "expected_price": "0.03050000",
            "description": "Standard usage: 1000 in, 500 out, 2 tool calls",
        },
        {
            "input_tokens": 100000,
            "output_tokens": 50000,
            "tool_calls": 0,
            "expected_price": "1.06000000",
            "description": "High token volume, no tool calls",
        },
    ],
}

ZERO_FEE_PRICING_CONFIG = {
    "model_id": "flat+token@v0",
    "model_version": "0.1.0",
    "description": DEFAULT_PRICING_CONFIG["description"],
    "params": {
        "flat_fee": "0.00",
        "input_price_per_token": "0.000003",
        "output_price_per_token": "0.000015",
        "tool_call_price": "0.005",
        "currency": "USD",
        "rounding_mode": "ROUND_HALF_UP",
        "decimal_places": 8,
    },
    "test_vectors": [
        {
            "input_tokens": 0,
            "output_tokens": 0,
            "tool_calls": 0,
            "expected_price": "0.00000000",
            "description": "Zero flat fee + empty meter = zero",
        },
    ],
}
