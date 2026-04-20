"""
Gateway Orchestrator.

Top-level request processing with D12 failure mode dispatch.
Coordinates: challenge -> meter -> pricing -> receipt -> settlement.

Decision D12 (LOCKED): See CLAUDE.md for failure mode table.
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, Optional, Set

from x402_gateway.common.envelope import envelope
from x402_gateway.common.errors import (
    E1006, E1007, E1008, E1012, make_error,
)
from x402_gateway.meter.engine import extract_meter
from x402_gateway.pricing.engine import calculate_price
from x402_gateway.protections.engine import check_price_ceiling
from x402_gateway.receipt.engine import build_receipt, sign_receipt


class IdempotencyStore:
    """In-memory idempotency store for receipt replay protection (C2).

    Tracks seen receipt_ids to prevent replay attacks.
    Production deployments should use Redis or a database.
    """

    def __init__(self, max_size: int = 100_000):
        self._seen: Set[str] = set()
        self._max_size = max_size

    def check_and_add(self, receipt_id: str) -> bool:
        """Return True if this is a new ID (not a replay). False if seen before."""
        if receipt_id in self._seen:
            return False
        if len(self._seen) >= self._max_size:
            # Evict oldest entries (simplified — production should use TTL)
            self._seen.clear()
        self._seen.add(receipt_id)
        return True

    def has_seen(self, receipt_id: str) -> bool:
        return receipt_id in self._seen


class GatewayDependencies:
    """Dependency container for gateway health checks (D12 dispatch)."""

    def __init__(
        self,
        *,
        idempotency_store_available: bool = True,
        facilitator_available: bool = True,
        enrichment_available: bool = True,
        signing_key_available: bool = True,
        otel_collector_available: bool = True,
        idempotency_store: Optional[IdempotencyStore] = None,
    ):
        self.idempotency_store_available = idempotency_store_available
        self.facilitator_available = facilitator_available
        self.enrichment_available = enrichment_available
        self.signing_key_available = signing_key_available
        self.otel_collector_available = otel_collector_available
        self.idempotency_store = idempotency_store


def check_health(deps: GatewayDependencies) -> Dict[str, Any]:
    """Check gateway dependency health. Returns aggregate status."""
    all_critical = (
        deps.idempotency_store_available
        and deps.signing_key_available
    )
    return {
        "status": "healthy" if all_critical else "degraded",
        "idempotency_store": deps.idempotency_store_available,
        "facilitator": deps.facilitator_available,
        "signing_key": deps.signing_key_available,
    }


def process_request(
    resource: str,
    otel_attributes: Optional[Dict[str, Any]],
    pricing_config: Dict[str, Any],
    deps: GatewayDependencies,
    *,
    payment_mode: str = "exact",
    signing_key: Optional[bytes] = None,
    key_id: str = "",
    signer=None,
    payment_proof: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Process a metered request through the gateway pipeline.

    Implements D12 failure mode dispatch:
    - Idempotency store down -> 503
    - Facilitator down + exact -> 503
    - Facilitator down + upto -> 202 (deferred settlement)
    - LS enrichment down -> degrade to Tier 0/1 only
    - Signing key down -> 500
    - OTel collector down -> server_observed meter

    Accepts either a Signer instance (preferred) or legacy
    signing_key bytes + key_id string.
    """
    # ---------------------------------------------------------------
    # D12 Row 1: Idempotency store unavailable -> fail closed (503)
    # ---------------------------------------------------------------
    if not deps.idempotency_store_available:
        return envelope(
            module="GATEWAY",
            body={},
            errors=[make_error(E1006, "GATEWAY", "Idempotency store unavailable")],
            meta={"http_status": 503},
        )

    # ---------------------------------------------------------------
    # D12 Row 4: Signing key unavailable -> fail closed (500)
    # ---------------------------------------------------------------
    if not deps.signing_key_available or (signer is None and signing_key is None):
        return envelope(
            module="GATEWAY",
            body={},
            errors=[make_error(E1008, "GATEWAY", "Signing key unavailable")],
            meta={"http_status": 500},
        )

    # ---------------------------------------------------------------
    # D12 Row 2: Facilitator unavailable
    # exact -> fail closed (503), upto -> 202 deferred
    # ---------------------------------------------------------------
    facilitator_deferred = False
    if not deps.facilitator_available:
        if payment_mode == "exact":
            return envelope(
                module="GATEWAY",
                body={},
                errors=[make_error(E1007, "GATEWAY", "Facilitator unavailable (exact scheme)")],
                meta={"http_status": 503},
            )
        else:
            # upto: continue but mark settlement as deferred
            facilitator_deferred = True

    # ---------------------------------------------------------------
    # D12 Row 5: OTel collector unavailable -> server_observed meter
    # ---------------------------------------------------------------
    if not deps.otel_collector_available or otel_attributes is None:
        meter = {
            "tier": 0,
            "source": "server_observed",
            "input_tokens": 0,
            "output_tokens": 0,
            "tool_calls": 0,
        }
    else:
        meter = extract_meter(otel_attributes)

    # ---------------------------------------------------------------
    # D12 Row 3: Tier 2 enrichment unavailable -> degrade (drop the field)
    # ---------------------------------------------------------------
    if not deps.enrichment_available:
        meter.pop("enrichment", None)

    # ---------------------------------------------------------------
    # Pricing
    # ---------------------------------------------------------------
    amount = calculate_price(meter, pricing_config)

    # ---------------------------------------------------------------
    # C3 FIX: Consumer protection — price ceiling check
    # ---------------------------------------------------------------
    ok, ceiling_msg = check_price_ceiling(amount, scheme=payment_mode)
    if not ok:
        return envelope(
            module="GATEWAY",
            body={},
            errors=[make_error(E1012, "GATEWAY", ceiling_msg or "Price ceiling exceeded")],
            meta={"http_status": 422},
        )

    # ---------------------------------------------------------------
    # Receipt (M4 FIX: bind receipt to payment proof via payment_hash)
    # ---------------------------------------------------------------
    payment_hash = None
    if payment_proof:
        payment_hash = "sha256:" + hashlib.sha256(payment_proof.encode("utf-8")).hexdigest()

    receipt = build_receipt(
        resource=resource,
        meter=meter,
        amount=amount,
        currency=pricing_config["params"]["currency"],
        payment_hash=payment_hash,
    )

    if signer is not None:
        signed_receipt = sign_receipt(receipt, signer)
    else:
        signed_receipt = sign_receipt(receipt, key_id, signing_key)

    # ---------------------------------------------------------------
    # C2 FIX: Replay protection — record receipt_id
    # ---------------------------------------------------------------
    if deps.idempotency_store is not None:
        receipt_id = signed_receipt.get("receipt_id", "")
        if not deps.idempotency_store.check_and_add(receipt_id):
            return envelope(
                module="GATEWAY",
                body={},
                errors=[make_error(E1006, "GATEWAY", "Duplicate receipt_id (replay detected)")],
                meta={"http_status": 409},
            )

    # ---------------------------------------------------------------
    # D12 Row 2 (upto deferred): return 202 with settlement_tx: null
    # ---------------------------------------------------------------
    if facilitator_deferred:
        signed_receipt["settlement_tx"] = None
        return envelope(
            module="GATEWAY",
            body=signed_receipt,
            meta={"http_status": 202},
        )

    return envelope(
        module="GATEWAY",
        body=signed_receipt,
        meta={"http_status": 200},
    )
