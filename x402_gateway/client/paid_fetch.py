"""
paidFetch Client Helper.

Automatically handles the HTTP 402 payment flow:
1. Make initial request
2. If 402: extract challenge, call payment_provider, retry with payment
3. If 200: extract and verify receipt
4. Return (response, receipt, verified)
"""

from __future__ import annotations

import asyncio
import inspect
import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Dict, Optional, Union

import httpx


@dataclass
class PaidResponse:
    """Result of a paid_fetch call."""

    status_code: int
    body: Dict[str, Any] = field(default_factory=dict)
    receipt: Optional[Dict[str, Any]] = None
    verified: bool = False
    challenge: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


def _safe_decimal_check(value: str) -> Optional[Decimal]:
    """Parse a decimal string safely. Returns None if invalid."""
    try:
        d = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not d.is_finite():
        return None
    return d


async def paid_fetch(
    url: str,
    *,
    payment_provider: Union[Callable[[Dict[str, Any]], str], Any],
    verify_receipts: bool = True,
    verifier=None,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    max_price: Optional[str] = None,
    client: Optional[httpx.AsyncClient] = None,
) -> PaidResponse:
    """
    Make a request that handles the 402 payment flow automatically.

    Args:
        url: The URL to request.
        payment_provider: Callable (sync or async) that takes a challenge dict
                         and returns a payment proof string for the X-Payment header.
        verify_receipts: Whether to verify receipt signatures.
        verifier: Signer or Ed25519Verifier for receipt verification.
        method: HTTP method (GET, POST, etc.).
        headers: Additional request headers.
        json_body: JSON body for POST/PUT requests.
        max_price: Maximum acceptable price (reject if challenge exceeds).
        client: Optional httpx.AsyncClient (one is created if not provided).

    Returns:
        PaidResponse with status, body, receipt, and verification status.
    """
    own_client = client is None
    if own_client:
        client = httpx.AsyncClient()

    try:
        req_headers = dict(headers or {})

        # Step 1: Make initial request
        resp = await _make_request(client, method, url, req_headers, json_body)

        # Step 2: If not 402, return as-is
        if resp.status_code != 402:
            return _build_response(resp, verify_receipts, verifier)

        # Step 3: Parse 402 challenge
        try:
            challenge = resp.json()
        except Exception:
            return PaidResponse(
                status_code=402,
                error="Failed to parse 402 challenge body",
            )

        # Step 4: Check max_price (H2 FIX: validate Decimal, reject NaN/missing)
        if max_price is not None:
            challenge_amount_str = challenge.get("payment_required", {}).get("amount")
            if challenge_amount_str is None:
                return PaidResponse(
                    status_code=402,
                    challenge=challenge,
                    error="Challenge missing payment_required.amount — rejecting",
                )
            challenge_amount = _safe_decimal_check(str(challenge_amount_str))
            max_price_d = _safe_decimal_check(max_price)
            if challenge_amount is None or max_price_d is None:
                return PaidResponse(
                    status_code=402,
                    challenge=challenge,
                    error=f"Invalid price value: challenge={challenge_amount_str!r}, max={max_price!r}",
                )
            if challenge_amount > max_price_d:
                return PaidResponse(
                    status_code=402,
                    challenge=challenge,
                    error=f"Challenge amount ${challenge_amount_str} exceeds max_price ${max_price}",
                )

        # Step 5: Get payment proof from provider (H6 FIX: support async providers)
        if inspect.iscoroutinefunction(payment_provider):
            payment_proof = await payment_provider(challenge)
        else:
            payment_proof = payment_provider(challenge)

        # Step 6: Retry with payment header
        req_headers["X-Payment"] = payment_proof
        resp = await _make_request(client, method, url, req_headers, json_body)

        return _build_response(resp, verify_receipts, verifier)

    finally:
        if own_client:
            await client.aclose()


async def _make_request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    headers: Dict[str, str],
    json_body: Optional[Dict[str, Any]],
) -> httpx.Response:
    """Make an HTTP request."""
    if method.upper() in ("POST", "PUT", "PATCH") and json_body is not None:
        return await client.request(method, url, headers=headers, json=json_body)
    return await client.request(method, url, headers=headers)


def _build_response(
    resp: httpx.Response,
    verify_receipts: bool,
    verifier,
) -> PaidResponse:
    """Build a PaidResponse from an httpx response."""
    error = None
    try:
        body = resp.json()
    except Exception:
        body = {}

    receipt = None
    verified = False

    # Extract receipt from body or header
    if isinstance(body, dict) and "receipt" in body:
        receipt = body["receipt"]
    else:
        receipt_header = resp.headers.get("X-Cognitive-Receipt")
        if receipt_header:
            try:
                receipt = json.loads(receipt_header)
            except (json.JSONDecodeError, TypeError):
                # M10 FIX: report parse failure instead of silently swallowing
                error = "Failed to parse X-Cognitive-Receipt header as JSON"

    # Verify if requested
    if receipt and verify_receipts and verifier is not None:
        from x402_gateway.receipt.engine import verify_receipt
        verified = verify_receipt(receipt, verifier)

    return PaidResponse(
        status_code=resp.status_code,
        body=body,
        receipt=receipt,
        verified=verified,
        error=error,
    )
