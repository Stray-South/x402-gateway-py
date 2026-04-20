"""
MVP Gate Test 4: JCS Canonicalization Determinism.

Validates that receipt signing uses RFC 8785 JCS canonicalization
and that identical receipts always produce identical canonical forms.

Decision references: Receipt signing spec (JCS/RFC 8785).
"""

from __future__ import annotations

import pytest


@pytest.mark.mvp_gate
class TestJCSCanonicalization:
    """Gate 4: JCS canonicalization must be deterministic and RFC 8785 compliant."""

    def test_same_receipt_same_canonical_bytes(self, signing_key, key_id):
        """Two identical receipt dicts must produce identical JCS output."""
        from x402_gateway.receipt.engine import sign_receipt
        receipt_body = {
            "receipt_id": "550e8400-e29b-41d4-a716-446655440000",
            "spec_version": "receipt-v1",
            "timestamp": "2026-03-02T12:00:00+00:00",
            "resource": "https://api.example.com/v1/chat",
            "meter": {"tier": 1, "source": "otel_span",
                      "input_tokens": 1000, "output_tokens": 500,
                      "tool_calls": 2},
            "pricing": {"model_id": "flat+token@v0", "model_version": "0.1.0"},
            "amount": "0.03050000",
            "currency": "USD",
        }
        signed_a = sign_receipt(dict(receipt_body), key_id, signing_key)
        signed_b = sign_receipt(dict(receipt_body), key_id, signing_key)
        assert signed_a["signature"]["value"] == signed_b["signature"]["value"]

    def test_key_order_does_not_matter(self, signing_key, key_id):
        """Same data in different key order must produce same signature."""
        from x402_gateway.receipt.engine import sign_receipt
        receipt_a = {
            "receipt_id": "test-id",
            "spec_version": "receipt-v1",
            "amount": "0.01000000",
            "currency": "USD",
            "resource": "https://example.com",
            "timestamp": "2026-03-02T12:00:00+00:00",
            "meter": {"tier": 0, "source": "otel_span"},
            "pricing": {"model_id": "flat+token@v0", "model_version": "0.1.0"},
        }
        # Same data, different insertion order
        receipt_b = {
            "currency": "USD",
            "amount": "0.01000000",
            "meter": {"source": "otel_span", "tier": 0},
            "pricing": {"model_version": "0.1.0", "model_id": "flat+token@v0"},
            "receipt_id": "test-id",
            "resource": "https://example.com",
            "spec_version": "receipt-v1",
            "timestamp": "2026-03-02T12:00:00+00:00",
        }
        signed_a = sign_receipt(receipt_a, key_id, signing_key)
        signed_b = sign_receipt(receipt_b, key_id, signing_key)
        assert signed_a["signature"]["value"] == signed_b["signature"]["value"]

    def test_signature_excluded_from_canonical_form(self, signing_key, key_id):
        """Pre-existing signature field must be excluded before canonicalization."""
        from x402_gateway.receipt.engine import sign_receipt
        receipt_body = {
            "receipt_id": "test-id",
            "spec_version": "receipt-v1",
            "timestamp": "2026-03-02T12:00:00+00:00",
            "resource": "https://example.com",
            "meter": {"tier": 0, "source": "otel_span"},
            "pricing": {"model_id": "flat+token@v0", "model_version": "0.1.0"},
            "amount": "0.01000000",
            "currency": "USD",
        }
        # Sign without pre-existing signature
        signed_clean = sign_receipt(dict(receipt_body), key_id, signing_key)
        # Sign with a bogus pre-existing signature
        receipt_with_sig = dict(receipt_body)
        receipt_with_sig["signature"] = {"algorithm": "fake", "key_id": "fake", "value": "fake"}
        signed_dirty = sign_receipt(receipt_with_sig, key_id, signing_key)
        assert signed_clean["signature"]["value"] == signed_dirty["signature"]["value"]

    def test_different_receipts_different_signatures(self, signing_key, key_id):
        """Different receipt content must produce different signatures."""
        from x402_gateway.receipt.engine import sign_receipt
        base = {
            "receipt_id": "test-id",
            "spec_version": "receipt-v1",
            "timestamp": "2026-03-02T12:00:00+00:00",
            "resource": "https://example.com",
            "meter": {"tier": 0, "source": "otel_span"},
            "pricing": {"model_id": "flat+token@v0", "model_version": "0.1.0"},
            "currency": "USD",
        }
        receipt_a = {**base, "amount": "0.01000000"}
        receipt_b = {**base, "amount": "0.02000000"}
        signed_a = sign_receipt(receipt_a, key_id, signing_key)
        signed_b = sign_receipt(receipt_b, key_id, signing_key)
        assert signed_a["signature"]["value"] != signed_b["signature"]["value"]
