"""
Server Middleware Tests.

Validates the 402 payment flow:
- Unpaid request -> 402 + challenge body
- Paid request -> 200 + signed receipt
- Receipt in response validates against schema
- Challenge conforms to schema
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def app(ed25519_signer, default_pricing_config, healthy_deps):
    """Create a test FastAPI app with middleware."""
    from x402_gateway.server.app import create_app
    return create_app(
        signer=ed25519_signer,
        pricing_config=default_pricing_config,
        recipient="0xTestRecipient",
        deps=healthy_deps,
    )


@pytest.fixture
def client(app):
    """Test client for the FastAPI app."""
    return TestClient(app)


class TestPaymentFlow:
    """HTTP 402 payment flow via middleware."""

    def test_unpaid_request_returns_402(self, client):
        """Request without X-Payment header returns 402 + challenge."""
        resp = client.get("/v1/chat")
        assert resp.status_code == 402
        body = resp.json()
        assert body["x402_version"] == "1"
        assert "payment_required" in body
        assert "accepts" in body
        assert "extensions" in body

    def test_paid_request_returns_200_with_receipt(self, client):
        """Request with X-Payment header returns 200 + receipt."""
        resp = client.get("/v1/chat", headers={"X-Payment": "proof-abc1234567890"})
        assert resp.status_code == 200
        body = resp.json()
        assert "receipt" in body
        receipt = body["receipt"]
        assert receipt["spec_version"] == "receipt-v1"
        assert receipt["signature"]["algorithm"] == "ed25519"
        assert receipt["signature"]["value"] != ""

    def test_receipt_in_header(self, client):
        """Signed receipt is also available in X-Cognitive-Receipt header."""
        resp = client.get("/v1/chat", headers={"X-Payment": "proof-abc1234567890"})
        assert resp.status_code == 200
        receipt_header = resp.headers.get("X-Cognitive-Receipt")
        assert receipt_header is not None
        receipt = json.loads(receipt_header)
        assert receipt["spec_version"] == "receipt-v1"

    def test_challenge_conforms_to_schema(self, client):
        """402 challenge body conforms to challenge_402.schema.json."""
        from tests.helpers.schema_validator import validate_against_schema
        resp = client.get("/v1/chat")
        assert resp.status_code == 402
        validate_against_schema(resp.json(), "challenge_402.schema.json")

    def test_receipt_conforms_to_schema(self, client):
        """Receipt from paid request conforms to receipt_v1.schema.json."""
        from tests.helpers.schema_validator import validate_against_schema
        resp = client.get("/v1/chat", headers={"X-Payment": "proof-abc1234567890"})
        assert resp.status_code == 200
        receipt = resp.json()["receipt"]
        validate_against_schema(receipt, "receipt_v1.schema.json")

    def test_receipt_verifies(self, client, ed25519_signer):
        """Receipt from server can be verified with the signer."""
        from x402_gateway.receipt import verify_receipt
        resp = client.get("/v1/chat", headers={"X-Payment": "proof-abc1234567890"})
        receipt = resp.json()["receipt"]
        assert verify_receipt(receipt, ed25519_signer)

    def test_challenge_includes_recipient(self, client):
        """402 challenge includes the configured recipient."""
        resp = client.get("/v1/chat")
        body = resp.json()
        assert body["payment_required"]["recipient"] == "0xTestRecipient"

    def test_challenge_includes_cognitive_meter(self, client):
        """402 challenge has extensions.cognitive_meter."""
        resp = client.get("/v1/chat")
        body = resp.json()
        cm = body["extensions"]["cognitive_meter"]
        assert cm["pricing_model"] == "flat+token@v0"
        assert cm["receipt_signed"] is True
