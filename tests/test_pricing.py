"""
MVP Gate Test 3: Pricing Calculation Correctness.

Validates flat+token@v0 pricing against D13 spec:
- price = flat_fee + (input * input_price) + (output * output_price) + (tools * tool_price)
- Python Decimal with ROUND_HALF_UP to 8 decimal places
- Empty-meter edge case: 0/0/0 => price == flat_fee

Decision references: D13 (pricing model, LOCKED).
Schema: schemas/pricing_flat_token_v0.schema.json
"""

from __future__ import annotations

import pytest

from tests.helpers.assertions import assert_decimal_string


@pytest.mark.mvp_gate
class TestPricingCalculation:
    """Gate 3: flat+token@v0 pricing must match D13 spec exactly."""

    def test_empty_meter_equals_flat_fee(self, default_pricing_config):
        """D13 mandatory edge case: 0 input, 0 output, 0 tool_calls => flat_fee."""
        from x402_gateway.pricing import calculate_price
        meter = {"input_tokens": 0, "output_tokens": 0, "tool_calls": 0}
        price = calculate_price(meter, default_pricing_config)
        assert price == "0.01000000"

    def test_standard_usage(self, default_pricing_config):
        """1000 input + 500 output + 2 tools at default rates."""
        from x402_gateway.pricing import calculate_price
        meter = {"input_tokens": 1000, "output_tokens": 500, "tool_calls": 2}
        price = calculate_price(meter, default_pricing_config)
        # 0.01 + (1000 * 0.000003) + (500 * 0.000015) + (2 * 0.005)
        # = 0.01 + 0.003 + 0.0075 + 0.01 = 0.0305
        assert price == "0.03050000"

    def test_high_volume_no_tools(self, default_pricing_config):
        """100k input + 50k output + 0 tools."""
        from x402_gateway.pricing import calculate_price
        meter = {"input_tokens": 100000, "output_tokens": 50000, "tool_calls": 0}
        price = calculate_price(meter, default_pricing_config)
        # 0.01 + (100000 * 0.000003) + (50000 * 0.000015) + 0
        # = 0.01 + 0.3 + 0.75 = 1.06
        assert price == "1.06000000"

    def test_all_test_vectors_pass(self, default_pricing_config):
        """Every test_vector in the config must produce its expected_price."""
        from x402_gateway.pricing import calculate_price
        for vector in default_pricing_config["test_vectors"]:
            meter = {
                "input_tokens": vector["input_tokens"],
                "output_tokens": vector["output_tokens"],
                "tool_calls": vector["tool_calls"],
            }
            price = calculate_price(meter, default_pricing_config)
            assert price == vector["expected_price"], (
                f"Vector '{vector.get('description', '?')}': "
                f"expected {vector['expected_price']}, got {price}"
            )

    def test_price_is_decimal_string(self, default_pricing_config):
        """Result must be a string with <= 8 decimal places."""
        from x402_gateway.pricing import calculate_price
        meter = {"input_tokens": 1, "output_tokens": 1, "tool_calls": 0}
        price = calculate_price(meter, default_pricing_config)
        assert_decimal_string(price, decimal_places=8)

    def test_zero_fee_zero_usage(self, zero_fee_pricing_config):
        """Zero flat fee + zero usage = zero price."""
        from x402_gateway.pricing import calculate_price
        meter = {"input_tokens": 0, "output_tokens": 0, "tool_calls": 0}
        price = calculate_price(meter, zero_fee_pricing_config)
        assert price == "0.00000000"

    def test_rounding_half_up(self):
        """Verify ROUND_HALF_UP behavior at the rounding boundary."""
        from x402_gateway.pricing import calculate_price
        config = {
            "model_id": "flat+token@v0",
            "model_version": "0.1.0",
            "description": "test",
            "params": {
                "flat_fee": "0.00",
                "input_price_per_token": "0.000000005",
                "output_price_per_token": "0.00",
                "tool_call_price": "0.00",
                "currency": "USD",
                "rounding_mode": "ROUND_HALF_UP",
                "decimal_places": 8,
            },
            "test_vectors": [
                {"input_tokens": 0, "output_tokens": 0, "tool_calls": 0,
                 "expected_price": "0.00000000"},
            ],
        }
        meter = {"input_tokens": 1, "output_tokens": 0, "tool_calls": 0}
        price = calculate_price(meter, config)
        # 1 * 0.000000005 = 0.000000005 -> ROUND_HALF_UP at 8 places -> 0.00000001
        assert price == "0.00000001"
