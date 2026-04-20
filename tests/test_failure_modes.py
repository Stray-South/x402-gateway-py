"""
MVP Gate Test 8: Gateway Failure Mode Behavior.

Validates the D12 failure mode table:
- Payment-critical paths fail closed
- Enrichment paths degrade gracefully
"""

from __future__ import annotations

import pytest


@pytest.mark.mvp_gate
class TestFailureModes:
    """Gate 8: Gateway must implement D12 failure mode table exactly."""

    def test_idempotency_store_down_returns_503(
        self, deps_no_idempotency, tier_1_span, default_pricing_config,
        signing_key, key_id,
    ):
        """D12 row 1: Idempotency store unavailable -> fail closed -> 503."""
        from x402_gateway.gateway import process_request
        result = process_request(
            resource="https://api.example.com/v1/chat",
            otel_attributes=tier_1_span,
            pricing_config=default_pricing_config,
            deps=deps_no_idempotency,
            signing_key=signing_key,
            key_id=key_id,
        )
        assert result["meta"].get("http_status") == 503
        assert any(e["code"] == "E1006" for e in result["errors"])

    def test_facilitator_down_exact_returns_503(
        self, deps_no_facilitator, tier_1_span, default_pricing_config,
        signing_key, key_id,
    ):
        """D12 row 2: Facilitator unavailable + exact scheme -> fail closed -> 503."""
        from x402_gateway.gateway import process_request
        result = process_request(
            resource="https://api.example.com/v1/chat",
            otel_attributes=tier_1_span,
            pricing_config=default_pricing_config,
            deps=deps_no_facilitator,
            payment_mode="exact",
            signing_key=signing_key,
            key_id=key_id,
        )
        assert result["meta"].get("http_status") == 503
        assert any(e["code"] == "E1007" for e in result["errors"])

    def test_enrichment_down_degrades_gracefully(
        self, deps_no_enrichment, tier_1_span, default_pricing_config,
        signing_key, key_id,
    ):
        """D12 row 3: enrichment unavailable -> degrade to Tier 0/1, meter.enrichment absent."""
        from x402_gateway.gateway import process_request
        result = process_request(
            resource="https://api.example.com/v1/chat",
            otel_attributes=tier_1_span,
            pricing_config=default_pricing_config,
            deps=deps_no_enrichment,
            signing_key=signing_key,
            key_id=key_id,
        )
        assert result["meta"].get("http_status") == 200
        receipt = result["body"]
        assert "enrichment" not in receipt.get("meter", {})

    def test_signing_key_down_returns_500(
        self, deps_no_signing_key, tier_1_span, default_pricing_config,
    ):
        """D12 row 4: Signing key unavailable -> fail closed -> 500."""
        from x402_gateway.gateway import process_request
        result = process_request(
            resource="https://api.example.com/v1/chat",
            otel_attributes=tier_1_span,
            pricing_config=default_pricing_config,
            deps=deps_no_signing_key,
            signing_key=None,
            key_id="",
        )
        assert result["meta"].get("http_status") == 500
        assert any(e["code"] == "E1008" for e in result["errors"])

    def test_otel_down_degrades_to_server_observed(
        self, deps_no_otel, default_pricing_config,
        signing_key, key_id,
    ):
        """D12 row 5: OTel collector down -> server_observed meter."""
        from x402_gateway.gateway import process_request
        result = process_request(
            resource="https://api.example.com/v1/chat",
            otel_attributes=None,  # No OTel data available
            pricing_config=default_pricing_config,
            deps=deps_no_otel,
            signing_key=signing_key,
            key_id=key_id,
        )
        assert result["meta"].get("http_status") == 200
        receipt = result["body"]
        assert receipt.get("meter", {}).get("source") == "server_observed"
