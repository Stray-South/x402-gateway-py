"""
Well-Known Endpoint Tests.

Validates the /.well-known/ discovery endpoints.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def app(ed25519_signer, default_pricing_config, healthy_deps):
    from x402_gateway.server.app import create_app
    return create_app(
        signer=ed25519_signer,
        pricing_config=default_pricing_config,
        recipient="0xTestRecipient",
        deps=healthy_deps,
    )


@pytest.fixture
def client(app):
    return TestClient(app)


class TestWellKnownEndpoints:
    """/.well-known/ discovery endpoints."""

    def test_keys_endpoint_returns_jwk_set(self, client):
        """Keys endpoint returns a JWK Set with Ed25519 public key."""
        resp = client.get("/.well-known/cognitive-receipt-keys.json")
        assert resp.status_code == 200
        body = resp.json()
        assert "keys" in body
        assert len(body["keys"]) >= 1
        key = body["keys"][0]
        assert key["kty"] == "OKP"
        assert key["crv"] == "Ed25519"
        assert key["alg"] == "EdDSA"
        assert "x" in key
        assert "kid" in key

    def test_pricing_endpoint_returns_current_config(self, client):
        """Pricing endpoint returns current rates."""
        resp = client.get("/.well-known/cognitive-pricing.json")
        assert resp.status_code == 200
        body = resp.json()
        assert body["pricing_model_id"] == "flat+token@v0"
        assert body["currency"] == "USD"
        assert "rates" in body
        rates = body["rates"]
        assert "flat_fee" in rates
        assert "input_price_per_token" in rates
        assert "output_price_per_token" in rates
        assert "tool_call_price" in rates

    def test_pricing_history_endpoint(self, client):
        """Pricing history endpoint returns history array."""
        resp = client.get("/.well-known/cognitive-pricing-history.json")
        assert resp.status_code == 200
        body = resp.json()
        assert "history" in body
        assert isinstance(body["history"], list)

    def test_lease_policy_returns_not_supported(self, client):
        """Lease policy endpoint returns leases_supported: false for v0.1."""
        resp = client.get("/.well-known/cognitive-lease-policy.json")
        assert resp.status_code == 200
        body = resp.json()
        assert body["leases_supported"] is False

    def test_health_endpoint(self, client):
        """Health endpoint returns dependency status."""
        resp = client.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["idempotency_store"] is True
        assert body["signing_key"] is True
