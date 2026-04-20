"""
Multi-Model Pricing Tests.

Validates per-model pricing overrides, YAML config loading,
per-1K to per-token conversion, and default fallback behavior.
"""

from __future__ import annotations

import pytest


SAMPLE_YAML = """\
version: "0.1.0"
currency: USD
default:
  flat_fee: "0.01"
  input_price_per_1k: "3.00"
  output_price_per_1k: "15.00"
  tool_call_price: "0.005"
models:
  "claude-sonnet-4-20250514":
    input_price_per_1k: "3.00"
    output_price_per_1k: "15.00"
  "gpt-4o":
    input_price_per_1k: "2.50"
    output_price_per_1k: "10.00"
  "claude-3-haiku-20240307":
    input_price_per_1k: "0.25"
    output_price_per_1k: "1.25"
"""


class TestPerTokenConversion:
    """per-1K to per-token rate conversion."""

    def test_standard_rate(self):
        from x402_gateway.pricing import per_1k_to_per_token
        result = per_1k_to_per_token("3.00")
        assert result == "0.003"

    def test_small_rate(self):
        from x402_gateway.pricing import per_1k_to_per_token
        result = per_1k_to_per_token("0.25")
        assert result == "0.00025"

    def test_zero_rate(self):
        from x402_gateway.pricing import per_1k_to_per_token
        result = per_1k_to_per_token("0")
        assert result == "0"


class TestYAMLConfigLoading:
    """YAML config loading and conversion."""

    def test_yaml_loads_correctly(self):
        from x402_gateway.pricing import load_pricing_yaml_str
        config = load_pricing_yaml_str(SAMPLE_YAML)
        assert config["model_id"] == "flat+token@v0"
        assert config["params"]["currency"] == "USD"
        assert config["params"]["flat_fee"] == "0.01"

    def test_yaml_converts_per_1k_to_per_token(self):
        from x402_gateway.pricing import load_pricing_yaml_str
        config = load_pricing_yaml_str(SAMPLE_YAML)
        # 3.00 per 1K = 0.003 per token
        assert config["params"]["input_price_per_token"] == "0.003"
        # 15.00 per 1K = 0.015 per token
        assert config["params"]["output_price_per_token"] == "0.015"

    def test_yaml_has_model_overrides(self):
        from x402_gateway.pricing import load_pricing_yaml_str
        config = load_pricing_yaml_str(SAMPLE_YAML)
        assert "gpt-4o" in config["model_overrides"]
        assert "claude-3-haiku-20240307" in config["model_overrides"]

    def test_yaml_generates_empty_meter_test_vector(self):
        from x402_gateway.pricing import load_pricing_yaml_str
        config = load_pricing_yaml_str(SAMPLE_YAML)
        assert len(config["test_vectors"]) >= 1
        empty = config["test_vectors"][0]
        assert empty["input_tokens"] == 0
        assert empty["output_tokens"] == 0
        assert empty["expected_price"] == "0.01"


class TestModelOverrideResolution:
    """Per-model pricing override resolution."""

    def test_default_rates_when_no_model(self):
        from x402_gateway.pricing import load_pricing_yaml_str, resolve_model_pricing
        config = load_pricing_yaml_str(SAMPLE_YAML)
        resolved = resolve_model_pricing(config, model=None)
        assert resolved["params"]["input_price_per_token"] == "0.003"

    def test_default_rates_when_unknown_model(self):
        from x402_gateway.pricing import load_pricing_yaml_str, resolve_model_pricing
        config = load_pricing_yaml_str(SAMPLE_YAML)
        resolved = resolve_model_pricing(config, model="unknown-model-xyz")
        # Falls back to default
        assert resolved["params"]["input_price_per_token"] == "0.003"

    def test_model_override_applied(self):
        from x402_gateway.pricing import load_pricing_yaml_str, resolve_model_pricing
        config = load_pricing_yaml_str(SAMPLE_YAML)
        resolved = resolve_model_pricing(config, model="gpt-4o")
        # gpt-4o: 2.50 per 1K = 0.0025 per token
        assert resolved["params"]["input_price_per_token"] == "0.0025"
        # gpt-4o: 10.00 per 1K = 0.01 per token
        assert resolved["params"]["output_price_per_token"] == "0.01"

    def test_haiku_cheaper_rates(self):
        from x402_gateway.pricing import load_pricing_yaml_str, resolve_model_pricing
        config = load_pricing_yaml_str(SAMPLE_YAML)
        resolved = resolve_model_pricing(config, model="claude-3-haiku-20240307")
        # haiku: 0.25 per 1K = 0.00025 per token
        assert resolved["params"]["input_price_per_token"] == "0.00025"


class TestMultiModelPricingIntegration:
    """End-to-end: model override -> calculate_price."""

    def test_default_model_price(self):
        from x402_gateway.pricing import calculate_price, load_pricing_yaml_str, resolve_model_pricing
        config = load_pricing_yaml_str(SAMPLE_YAML)
        resolved = resolve_model_pricing(config, model=None)
        meter = {"input_tokens": 1000, "output_tokens": 500, "tool_calls": 0}
        price = calculate_price(meter, resolved)
        # flat_fee=0.01, input=1000*0.003=3.0, output=500*0.015=7.5
        # total = 0.01 + 3.0 + 7.5 = 10.51
        assert price == "10.51000000"

    def test_gpt4o_model_price(self):
        from x402_gateway.pricing import calculate_price, load_pricing_yaml_str, resolve_model_pricing
        config = load_pricing_yaml_str(SAMPLE_YAML)
        resolved = resolve_model_pricing(config, model="gpt-4o")
        meter = {"input_tokens": 1000, "output_tokens": 500, "tool_calls": 0}
        price = calculate_price(meter, resolved)
        # flat_fee=0.01, input=1000*0.0025=2.5, output=500*0.01=5.0
        # total = 0.01 + 2.5 + 5.0 = 7.51
        assert price == "7.51000000"

    def test_haiku_model_price(self):
        from x402_gateway.pricing import calculate_price, load_pricing_yaml_str, resolve_model_pricing
        config = load_pricing_yaml_str(SAMPLE_YAML)
        resolved = resolve_model_pricing(config, model="claude-3-haiku-20240307")
        meter = {"input_tokens": 1000, "output_tokens": 500, "tool_calls": 0}
        price = calculate_price(meter, resolved)
        # flat_fee=0.01, input=1000*0.00025=0.25, output=500*0.00125=0.625
        # total = 0.01 + 0.25 + 0.625 = 0.885
        assert price == "0.88500000"

    def test_empty_meter_still_flat_fee(self):
        """Mandatory D13: empty meter always equals flat_fee regardless of model."""
        from x402_gateway.pricing import calculate_price, load_pricing_yaml_str, resolve_model_pricing
        config = load_pricing_yaml_str(SAMPLE_YAML)
        for model in [None, "gpt-4o", "claude-3-haiku-20240307"]:
            resolved = resolve_model_pricing(config, model=model)
            meter = {"input_tokens": 0, "output_tokens": 0, "tool_calls": 0}
            price = calculate_price(meter, resolved)
            assert price == "0.01000000", f"Failed for model={model}"

    def test_existing_pricing_tests_still_pass(self, default_pricing_config):
        """Regression: existing pricing config format still works."""
        from x402_gateway.pricing import calculate_price
        meter = {"input_tokens": 0, "output_tokens": 0, "tool_calls": 0}
        price = calculate_price(meter, default_pricing_config)
        assert price == "0.01000000"
