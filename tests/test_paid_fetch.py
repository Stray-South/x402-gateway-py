"""
paidFetch Client Tests.

Tests for the paid_fetch() async helper that handles the 402 payment flow.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

import httpx


# ---------------------------------------------------------------------------
# Helpers — build fake httpx.Response objects
# ---------------------------------------------------------------------------

def _make_response(status_code: int, json_body: dict, headers: dict | None = None) -> httpx.Response:
    """Build a fake httpx.Response with given status, JSON body, and optional headers."""
    content = json.dumps(json_body).encode("utf-8")
    resp_headers = {"content-type": "application/json"}
    if headers:
        resp_headers.update(headers)
    return httpx.Response(
        status_code=status_code,
        content=content,
        headers=resp_headers,
        request=httpx.Request("GET", "https://example.com/v1/chat"),
    )


def _make_challenge() -> dict:
    """Standard 402 challenge body."""
    return {
        "payment_required": {
            "amount": "0.01000000",
            "currency": "USD",
            "resource": "https://example.com/v1/chat",
            "pricing_model": "flat+token@v0",
        }
    }


def _make_receipt(ed25519_signer) -> dict:
    """Build and sign a receipt using Ed25519."""
    from x402_gateway.receipt import build_receipt, sign_receipt

    receipt = build_receipt(
        resource="https://example.com/v1/chat",
        meter={"tier": 0, "source": "otel_span",
               "input_tokens": 100, "output_tokens": 50, "tool_calls": 0},
        amount="0.01000000",
        currency="USD",
    )
    return sign_receipt(receipt, ed25519_signer)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestPaidFetch402Flow:
    """paid_fetch handles the 402 → pay → retry flow."""

    @pytest.mark.asyncio
    async def test_402_flow_retries_with_payment(self, ed25519_signer):
        """Initial 402 triggers payment_provider and retries with X-Payment header."""
        from x402_gateway.client import paid_fetch

        challenge = _make_challenge()
        signed_receipt = _make_receipt(ed25519_signer)

        call_count = 0

        async def mock_request(method, url, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                # First call: return 402 with challenge
                return _make_response(402, challenge)
            else:
                # Second call: return 200 with receipt
                return _make_response(200, {"result": "ok", "receipt": signed_receipt})

        client = AsyncMock(spec=httpx.AsyncClient)
        client.request = mock_request
        client.aclose = AsyncMock()

        result = await paid_fetch(
            "https://example.com/v1/chat",
            payment_provider=lambda c: "proof-token-123",
            verify_receipts=False,
            client=client,
        )

        assert result.status_code == 200
        assert result.body["result"] == "ok"
        assert result.receipt is not None
        assert call_count == 2

    @pytest.mark.asyncio
    async def test_402_flow_passes_challenge_to_provider(self, ed25519_signer):
        """payment_provider receives the parsed challenge dict."""
        from x402_gateway.client import paid_fetch

        challenge = _make_challenge()
        signed_receipt = _make_receipt(ed25519_signer)
        received_challenge = None

        def payment_provider(c):
            nonlocal received_challenge
            received_challenge = c
            return "proof-token"

        call_count = 0

        async def mock_request(method, url, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _make_response(402, challenge)
            return _make_response(200, {"receipt": signed_receipt})

        client = AsyncMock(spec=httpx.AsyncClient)
        client.request = mock_request
        client.aclose = AsyncMock()

        await paid_fetch(
            "https://example.com/v1/chat",
            payment_provider=payment_provider,
            verify_receipts=False,
            client=client,
        )

        assert received_challenge is not None
        assert received_challenge["payment_required"]["amount"] == "0.01000000"


class TestPaidFetchDirect200:
    """paid_fetch handles direct 200 responses (no payment needed)."""

    @pytest.mark.asyncio
    async def test_direct_200_no_payment(self):
        """Non-402 response returned directly without invoking payment_provider."""
        from x402_gateway.client import paid_fetch

        provider_called = False

        def payment_provider(c):
            nonlocal provider_called
            provider_called = True
            return "should-not-be-called"

        async def mock_request(method, url, **kwargs):
            return _make_response(200, {"result": "free"})

        client = AsyncMock(spec=httpx.AsyncClient)
        client.request = mock_request
        client.aclose = AsyncMock()

        result = await paid_fetch(
            "https://example.com/v1/free",
            payment_provider=payment_provider,
            verify_receipts=False,
            client=client,
        )

        assert result.status_code == 200
        assert result.body["result"] == "free"
        assert not provider_called


class TestPaidFetchReceiptVerification:
    """paid_fetch verifies receipts when requested."""

    @pytest.mark.asyncio
    async def test_receipt_verified_with_ed25519(self, ed25519_signer, ed25519_keypair):
        """Valid receipt is verified when verify_receipts=True."""
        from x402_gateway.client import paid_fetch
        from x402_gateway.signing import Ed25519Verifier

        signed_receipt = _make_receipt(ed25519_signer)
        _, vk = ed25519_keypair
        verifier = Ed25519Verifier(vk)

        async def mock_request(method, url, **kwargs):
            return _make_response(200, {"result": "ok", "receipt": signed_receipt})

        client = AsyncMock(spec=httpx.AsyncClient)
        client.request = mock_request
        client.aclose = AsyncMock()

        result = await paid_fetch(
            "https://example.com/v1/chat",
            payment_provider=lambda c: "proof",
            verify_receipts=True,
            verifier=verifier,
            client=client,
        )

        assert result.status_code == 200
        assert result.verified is True

    @pytest.mark.asyncio
    async def test_tampered_receipt_fails_verification(self, ed25519_signer, ed25519_keypair):
        """Tampered receipt fails verification."""
        from x402_gateway.client import paid_fetch
        from x402_gateway.signing import Ed25519Verifier

        signed_receipt = _make_receipt(ed25519_signer)
        signed_receipt["amount"] = "999.00000000"  # Tamper

        _, vk = ed25519_keypair
        verifier = Ed25519Verifier(vk)

        async def mock_request(method, url, **kwargs):
            return _make_response(200, {"result": "ok", "receipt": signed_receipt})

        client = AsyncMock(spec=httpx.AsyncClient)
        client.request = mock_request
        client.aclose = AsyncMock()

        result = await paid_fetch(
            "https://example.com/v1/chat",
            payment_provider=lambda c: "proof",
            verify_receipts=True,
            verifier=verifier,
            client=client,
        )

        assert result.status_code == 200
        assert result.verified is False

    @pytest.mark.asyncio
    async def test_receipt_from_header(self, ed25519_signer, ed25519_keypair):
        """Receipt extracted from X-Cognitive-Receipt header when not in body."""
        from x402_gateway.client import paid_fetch
        from x402_gateway.signing import Ed25519Verifier

        signed_receipt = _make_receipt(ed25519_signer)
        _, vk = ed25519_keypair
        verifier = Ed25519Verifier(vk)

        async def mock_request(method, url, **kwargs):
            return _make_response(
                200,
                {"result": "ok"},  # No receipt in body
                headers={"X-Cognitive-Receipt": json.dumps(signed_receipt)},
            )

        client = AsyncMock(spec=httpx.AsyncClient)
        client.request = mock_request
        client.aclose = AsyncMock()

        result = await paid_fetch(
            "https://example.com/v1/chat",
            payment_provider=lambda c: "proof",
            verify_receipts=True,
            verifier=verifier,
            client=client,
        )

        assert result.receipt is not None
        assert result.verified is True


class TestPaidFetchMaxPrice:
    """paid_fetch rejects challenges exceeding max_price."""

    @pytest.mark.asyncio
    async def test_max_price_exceeded(self):
        """Challenge amount > max_price returns error without retrying."""
        from x402_gateway.client import paid_fetch

        challenge = _make_challenge()  # amount = 0.01

        call_count = 0

        async def mock_request(method, url, **kwargs):
            nonlocal call_count
            call_count += 1
            return _make_response(402, challenge)

        client = AsyncMock(spec=httpx.AsyncClient)
        client.request = mock_request
        client.aclose = AsyncMock()

        result = await paid_fetch(
            "https://example.com/v1/chat",
            payment_provider=lambda c: "proof",
            max_price="0.005",  # Less than challenge amount of 0.01
            client=client,
        )

        assert result.status_code == 402
        assert result.error is not None
        assert "exceeds" in result.error
        assert call_count == 1  # Only the initial request, no retry

    @pytest.mark.asyncio
    async def test_max_price_acceptable(self, ed25519_signer):
        """Challenge amount <= max_price proceeds normally."""
        from x402_gateway.client import paid_fetch

        challenge = _make_challenge()  # amount = 0.01
        signed_receipt = _make_receipt(ed25519_signer)

        call_count = 0

        async def mock_request(method, url, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _make_response(402, challenge)
            return _make_response(200, {"receipt": signed_receipt})

        client = AsyncMock(spec=httpx.AsyncClient)
        client.request = mock_request
        client.aclose = AsyncMock()

        result = await paid_fetch(
            "https://example.com/v1/chat",
            payment_provider=lambda c: "proof",
            max_price="1.00",  # More than challenge amount
            verify_receipts=False,
            client=client,
        )

        assert result.status_code == 200
        assert call_count == 2


class TestPaidFetchErrorHandling:
    """paid_fetch handles error cases gracefully."""

    @pytest.mark.asyncio
    async def test_unparseable_402_body(self):
        """402 with non-JSON body returns error."""
        from x402_gateway.client import paid_fetch

        async def mock_request(method, url, **kwargs):
            return httpx.Response(
                status_code=402,
                content=b"not json",
                headers={"content-type": "text/plain"},
                request=httpx.Request("GET", "https://example.com/v1/chat"),
            )

        client = AsyncMock(spec=httpx.AsyncClient)
        client.request = mock_request
        client.aclose = AsyncMock()

        result = await paid_fetch(
            "https://example.com/v1/chat",
            payment_provider=lambda c: "proof",
            client=client,
        )

        assert result.status_code == 402
        assert result.error is not None
        assert "parse" in result.error.lower()
