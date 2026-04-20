"""
Cognitive Receipt Middleware.

FastAPI middleware that implements the 402 payment gating flow:
1. Check for X-Payment header
2. If absent: return 402 + challenge body
3. If present: validate payment proof, enforce protections,
   process through gateway pipeline
4. Return 200 + response + receipt
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Dict, List, Optional

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from x402_gateway.challenge.engine import build_challenge
from x402_gateway.gateway.engine import GatewayDependencies, process_request
from x402_gateway.protections.engine import check_price_ceiling, detect_anomaly
from x402_gateway.signing.engine import Signer


# Default payment validator: requires non-empty, minimum-length proof string.
# In production, replace with a validator that checks against a facilitator
# (e.g., verify on-chain transaction hash, check payment channel signature).
def _default_payment_validator(payment_proof: str) -> bool:
    """Validate payment proof format.

    Default implementation requires a non-empty proof string of at least
    16 characters. Production deployments MUST replace this with actual
    cryptographic verification against a facilitator or chain.
    """
    if not payment_proof or not isinstance(payment_proof, str):
        return False
    if len(payment_proof.strip()) < 16:
        return False
    return True


class CognitiveReceiptMiddleware:
    """Middleware that gates requests behind HTTP 402 payment.

    For requests without a payment header, returns 402 + challenge.
    For requests with a valid payment header, processes through the gateway
    pipeline and returns 200 + response + signed receipt.
    """

    def __init__(
        self,
        *,
        signer: Signer,
        pricing_config: Dict[str, Any],
        recipient: str,
        deps: Optional[GatewayDependencies] = None,
        max_request_price: str = "10.00000000",
        scheme: str = "exact",
        network: str = "eip155:8453",
        payment_validator: Optional[Callable[[str], bool]] = None,
        recent_amounts: Optional[List[str]] = None,
    ):
        self.signer = signer
        self.pricing_config = pricing_config
        self.recipient = recipient
        self.deps = deps or GatewayDependencies()
        self.max_request_price = max_request_price
        self.scheme = scheme
        self.network = network
        self.payment_validator = payment_validator or _default_payment_validator
        self._recent_amounts: List[str] = list(recent_amounts or [])

    def check_payment(self, request: Request) -> Optional[str]:
        """Extract payment proof from request headers. Returns None if absent."""
        return (
            request.headers.get("X-Payment")
            or request.headers.get("x-payment")
        )

    def validate_payment(self, payment_proof: str) -> bool:
        """Validate a payment proof string. Returns True if valid."""
        return self.payment_validator(payment_proof)

    def build_402_response(self, resource: str) -> JSONResponse:
        """Build a 402 Payment Required response with challenge body."""
        challenge = build_challenge(
            resource=resource,
            pricing_config=self.pricing_config,
            recipient=self.recipient,
            accepts=[{"scheme": self.scheme, "network": self.network}],
        )
        return JSONResponse(status_code=402, content=challenge)

    def process_paid_request(
        self,
        resource: str,
        otel_attributes: Optional[Dict[str, Any]] = None,
        payment_proof: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Process a paid request through the gateway pipeline.

        Returns the gateway envelope with receipt in body.
        """
        return process_request(
            resource=resource,
            otel_attributes=otel_attributes,
            pricing_config=self.pricing_config,
            deps=self.deps,
            payment_mode=self.scheme,
            signer=self.signer,
            payment_proof=payment_proof,
        )

    async def handle_request(
        self,
        request: Request,
        otel_attributes: Optional[Dict[str, Any]] = None,
        response_body: Optional[Dict[str, Any]] = None,
    ) -> Response:
        """Handle a request through the 402 payment flow.

        Args:
            request: The incoming HTTP request.
            otel_attributes: OTel span attributes from upstream response.
            response_body: The upstream response body (if proxied).

        Returns:
            402 if unpaid, 403 if invalid payment, 200 with receipt if valid.
        """
        resource = str(request.url)
        payment = self.check_payment(request)

        if payment is None:
            return self.build_402_response(resource)

        # C1 FIX: Validate the payment proof before processing
        if not self.validate_payment(payment):
            return JSONResponse(
                status_code=403,
                content={"error": "Invalid payment proof", "code": "E1000"},
            )

        # Process through gateway pipeline (with payment proof for receipt binding)
        result = self.process_paid_request(resource, otel_attributes, payment_proof=payment)
        http_status = result.get("meta", {}).get("http_status", 200)

        if http_status != 200:
            return JSONResponse(
                status_code=http_status,
                content=result,
            )

        receipt = result.get("body", {})

        # C3 FIX: Enforce consumer protections on the computed price
        amount = receipt.get("amount", "0")

        # Price ceiling check
        ok, msg = check_price_ceiling(amount, scheme=self.scheme, ceiling=self.max_request_price)
        if not ok:
            return JSONResponse(
                status_code=422,
                content={"error": msg, "code": "E1012"},
            )

        # Anomaly detection
        is_anomaly, anomaly_msg = detect_anomaly(amount, self._recent_amounts)
        if is_anomaly:
            return JSONResponse(
                status_code=422,
                content={"error": anomaly_msg, "code": "E1013", "warning": True},
            )

        # Track amount for anomaly detection
        self._recent_amounts.append(amount)
        # Keep sliding window of recent amounts (last 100)
        if len(self._recent_amounts) > 100:
            self._recent_amounts = self._recent_amounts[-100:]

        # Build response with receipt
        content: Dict[str, Any] = {}
        if response_body:
            content["response"] = response_body
        content["receipt"] = receipt

        resp = JSONResponse(status_code=200, content=content)
        # Also include receipt as a header for easy extraction
        resp.headers["X-Cognitive-Receipt"] = json.dumps(receipt, default=str)
        return resp
