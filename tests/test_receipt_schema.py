"""
MVP Gate Test 1: Receipt Schema Conformance.

Validates that build_receipt() produces output conforming to
receipt_v1.schema.json. Tests both structural conformance and
field-level constraints.

Decision references: D13 (pricing model), receipt_v1 schema.
"""

from __future__ import annotations

import pytest

from tests.helpers.schema_validator import validate_against_schema
from tests.helpers.assertions import assert_valid_receipt, assert_decimal_string


@pytest.mark.mvp_gate
class TestReceiptSchemaConformance:
    """Gate 1: Receipt output must match receipt_v1.schema.json."""

    def test_receipt_has_all_required_fields(self):
        """Every required field in schema must be present in output."""
        from x402_gateway.receipt import build_receipt
        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 1, "source": "otel_span", "input_tokens": 100,
                   "output_tokens": 50, "tool_calls": 0},
            amount="0.01045000",
            currency="USD",
        )
        assert_valid_receipt(receipt)

    def test_receipt_validates_against_json_schema(self):
        """Receipt must pass full JSON Schema validation."""
        from x402_gateway.receipt import build_receipt
        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 0, "source": "otel_span", "input_tokens": 0,
                   "output_tokens": 0, "tool_calls": 0},
            amount="0.01000000",
            currency="USD",
        )
        validate_against_schema(receipt, "receipt_v1.schema.json")

    def test_receipt_spec_version_is_receipt_v1(self):
        """spec_version must be exactly 'receipt-v1'."""
        from x402_gateway.receipt import build_receipt
        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 0, "source": "otel_span", "input_tokens": 0,
                   "output_tokens": 0, "tool_calls": 0},
            amount="0.01000000",
            currency="USD",
        )
        assert receipt["spec_version"] == "receipt-v1"

    def test_receipt_amount_is_decimal_string(self):
        """amount field must be a decimal string with <= 8 decimal places."""
        from x402_gateway.receipt import build_receipt
        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 1, "source": "otel_span", "input_tokens": 1000,
                   "output_tokens": 500, "tool_calls": 2},
            amount="0.02050000",
            currency="USD",
        )
        assert_decimal_string(receipt["amount"])

    def test_receipt_meter_has_tier(self):
        """meter must include tier (0 or 1)."""
        from x402_gateway.receipt import build_receipt
        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 1, "source": "otel_span", "input_tokens": 100,
                   "output_tokens": 50, "tool_calls": 0},
            amount="0.01045000",
            currency="USD",
        )
        assert receipt["meter"]["tier"] in (0, 1)

    def test_receipt_with_enrichment_validates(self):
        """Receipt with meter.enrichment field must also validate."""
        from x402_gateway.receipt import build_receipt
        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 1, "source": "otel_span", "input_tokens": 100,
                   "output_tokens": 50, "tool_calls": 0,
                   "enrichment": {"label": "example", "score": 0.5}},
            amount="0.01045000",
            currency="USD",
        )
        validate_against_schema(receipt, "receipt_v1.schema.json")

    def test_receipt_without_enrichment_validates(self):
        """Receipt without meter.enrichment (degraded mode per D12) must validate."""
        from x402_gateway.receipt import build_receipt
        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 0, "source": "server_observed",
                   "input_tokens": 100, "output_tokens": 50, "tool_calls": 0},
            amount="0.01045000",
            currency="USD",
        )
        validate_against_schema(receipt, "receipt_v1.schema.json")
