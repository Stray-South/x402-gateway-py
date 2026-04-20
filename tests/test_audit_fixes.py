"""
Audit Fix Tests.

Validates all security, spec conformance, and code quality fixes
from the v0.1 audit. Organized by audit finding ID.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# C1: Payment proof validation
# ---------------------------------------------------------------------------

class TestPaymentValidation:
    """C1 FIX: Payment proof is validated, not just checked for existence."""

    def test_empty_payment_rejected(self, client_with_app):
        """Empty X-Payment header is rejected as invalid (403)."""
        client = client_with_app
        resp = client.get("/v1/chat", headers={"X-Payment": ""})
        # Empty string fails the payment validator → 403
        assert resp.status_code == 403

    def test_short_payment_rejected(self, client_with_app):
        """Payment proof shorter than 16 chars is rejected with 403."""
        client = client_with_app
        resp = client.get("/v1/chat", headers={"X-Payment": "too-short"})
        assert resp.status_code == 403
        assert resp.json()["code"] == "E1000"

    def test_valid_payment_accepted(self, client_with_app):
        """Payment proof >= 16 chars passes default validation."""
        client = client_with_app
        resp = client.get("/v1/chat", headers={"X-Payment": "valid-proof-1234567890"})
        assert resp.status_code == 200
        assert "receipt" in resp.json()

    def test_custom_validator(self, ed25519_signer, default_pricing_config, healthy_deps):
        """Custom payment_validator is used when provided."""
        from x402_gateway.server.app import create_app
        from x402_gateway.server.middleware import CognitiveReceiptMiddleware

        # Create app with a custom validator that requires "MAGIC:" prefix
        app = create_app(
            signer=ed25519_signer,
            pricing_config=default_pricing_config,
            deps=healthy_deps,
        )
        # Replace the middleware's validator at the route level
        # (simpler: just test the middleware directly)
        mw = CognitiveReceiptMiddleware(
            signer=ed25519_signer,
            pricing_config=default_pricing_config,
            recipient="test",
            deps=healthy_deps,
            payment_validator=lambda p: p.startswith("MAGIC:"),
        )
        assert mw.validate_payment("MAGIC:abc123def456") is True
        assert mw.validate_payment("wrong-prefix-abc") is False


# ---------------------------------------------------------------------------
# C2: Replay protection
# ---------------------------------------------------------------------------

class TestReplayProtection:
    """C2 FIX: IdempotencyStore prevents receipt_id replay."""

    def test_idempotency_store_check_and_add(self):
        """First time returns True, second time returns False."""
        from x402_gateway.gateway.engine import IdempotencyStore
        store = IdempotencyStore()
        assert store.check_and_add("receipt-001") is True
        assert store.check_and_add("receipt-001") is False

    def test_idempotency_store_different_ids(self):
        """Different IDs are tracked independently."""
        from x402_gateway.gateway.engine import IdempotencyStore
        store = IdempotencyStore()
        assert store.check_and_add("a") is True
        assert store.check_and_add("b") is True
        assert store.check_and_add("a") is False

    def test_idempotency_store_eviction(self):
        """Store evicts when max_size reached."""
        from x402_gateway.gateway.engine import IdempotencyStore
        store = IdempotencyStore(max_size=3)
        store.check_and_add("1")
        store.check_and_add("2")
        store.check_and_add("3")
        # Evicts on 4th add
        store.check_and_add("4")
        # After eviction, old entries are gone
        assert store.check_and_add("1") is True


# ---------------------------------------------------------------------------
# C3: Consumer protections wired into gateway
# ---------------------------------------------------------------------------

class TestProtectionsWired:
    """C3 FIX: Price ceiling enforced in gateway pipeline."""

    def test_gateway_rejects_price_above_ceiling(self, ed25519_signer, healthy_deps):
        """Gateway returns 422 when price exceeds $10 ceiling for exact scheme."""
        from x402_gateway.gateway.engine import process_request

        # Create config with extremely high flat fee
        expensive_config = {
            "model_id": "flat+token@v0",
            "params": {
                "flat_fee": "15.00000000",  # > $10 ceiling
                "input_price_per_token": "0",
                "output_price_per_token": "0",
                "tool_call_price": "0",
                "currency": "USD",
                "decimal_places": 8,
            },
        }
        result = process_request(
            resource="https://example.com/v1/chat",
            otel_attributes=None,
            pricing_config=expensive_config,
            deps=healthy_deps,
            payment_mode="exact",
            signer=ed25519_signer,
        )
        assert result["meta"]["http_status"] == 422
        assert result["errors"][0]["code"] == "E1012"


# ---------------------------------------------------------------------------
# H1: D12 upto + facilitator down → 202
# ---------------------------------------------------------------------------

class TestD12UptoDeferred:
    """H1 FIX: Facilitator down + upto scheme returns 202 with settlement_tx: null."""

    def test_facilitator_down_upto_returns_202(self, ed25519_signer, default_pricing_config):
        """upto scheme with facilitator down → 202 + deferred settlement."""
        from x402_gateway.gateway.engine import GatewayDependencies, process_request

        deps = GatewayDependencies(facilitator_available=False)
        result = process_request(
            resource="https://example.com/v1/chat",
            otel_attributes=None,
            pricing_config=default_pricing_config,
            deps=deps,
            payment_mode="upto",
            signer=ed25519_signer,
        )
        assert result["meta"]["http_status"] == 202
        receipt = result["body"]
        assert receipt["settlement_tx"] is None
        assert receipt["spec_version"] == "receipt-v1"


# ---------------------------------------------------------------------------
# H2+H3: Decimal validation (NaN, Infinity, negative)
# ---------------------------------------------------------------------------

class TestDecimalValidation:
    """H2+H3 FIX: Reject NaN, Infinity, and negative values."""

    def test_pricing_rejects_nan(self, default_pricing_config):
        """NaN in pricing config raises ValueError."""
        from x402_gateway.pricing.engine import calculate_price
        config = dict(default_pricing_config)
        config["params"] = dict(config["params"])
        config["params"]["flat_fee"] = "NaN"
        with pytest.raises(ValueError, match="must be a finite number"):
            calculate_price({"input_tokens": 0, "output_tokens": 0, "tool_calls": 0}, config)

    def test_pricing_rejects_infinity(self, default_pricing_config):
        """Infinity in pricing config raises ValueError."""
        from x402_gateway.pricing.engine import calculate_price
        config = dict(default_pricing_config)
        config["params"] = dict(config["params"])
        config["params"]["input_price_per_token"] = "Infinity"
        with pytest.raises(ValueError, match="must be a finite number"):
            calculate_price({"input_tokens": 100, "output_tokens": 0, "tool_calls": 0}, config)

    def test_pricing_rejects_negative(self, default_pricing_config):
        """Negative rate in pricing config raises ValueError."""
        from x402_gateway.pricing.engine import calculate_price
        config = dict(default_pricing_config)
        config["params"] = dict(config["params"])
        config["params"]["flat_fee"] = "-1.00"
        with pytest.raises(ValueError, match="must be non-negative"):
            calculate_price({"input_tokens": 0, "output_tokens": 0, "tool_calls": 0}, config)

    def test_negative_tokens_clamped_to_zero(self, default_pricing_config):
        """Negative token counts are clamped to 0 (M6 fix)."""
        from decimal import Decimal
        from x402_gateway.pricing.engine import calculate_price
        price = calculate_price(
            {"input_tokens": -1000, "output_tokens": -500, "tool_calls": -10},
            default_pricing_config,
        )
        # Should equal flat_fee only (negative tokens clamped to 0)
        expected_flat = default_pricing_config["params"]["flat_fee"]
        assert Decimal(price) == Decimal(expected_flat)

    def test_meter_clamps_negative_tokens(self):
        """extract_meter clamps negative OTel values to 0."""
        from x402_gateway.meter.engine import extract_meter
        meter = extract_meter({
            "gen_ai.usage.input_tokens": -100,
            "gen_ai.usage.output_tokens": -50,
        })
        assert meter["input_tokens"] == 0
        assert meter["output_tokens"] == 0

    def test_config_loading_rejects_negative_rate(self):
        """YAML config with negative rate raises ValueError."""
        from x402_gateway.pricing.config import load_pricing_yaml_str
        yaml_str = """
version: "0.1.0"
currency: USD
default:
  flat_fee: "-5.00"
  input_price_per_1k: "3.00"
  output_price_per_1k: "15.00"
"""
        with pytest.raises(ValueError, match="non-negative"):
            load_pricing_yaml_str(yaml_str)

    def test_client_max_price_rejects_nan(self):
        """Client rejects NaN challenge amount."""
        from x402_gateway.client.paid_fetch import _safe_decimal_check
        assert _safe_decimal_check("NaN") is None
        assert _safe_decimal_check("Infinity") is None
        assert _safe_decimal_check("not-a-number") is None
        assert _safe_decimal_check("1.50") is not None

    def test_protections_reject_nan(self):
        """Consumer protections reject NaN amounts."""
        from x402_gateway.protections.engine import check_price_ceiling
        with pytest.raises(ValueError, match="must be finite"):
            check_price_ceiling("NaN", scheme="exact")


# ---------------------------------------------------------------------------
# H5: Key file TOCTOU
# ---------------------------------------------------------------------------

class TestKeyFileSecurity:
    """H5 FIX: Key file created with restrictive permissions atomically."""

    def test_init_creates_key_with_600_perms(self):
        """Signing key file has 0o600 permissions."""
        import os
        import tempfile
        from x402_gateway.cli.init import init_command

        with tempfile.TemporaryDirectory() as tmpdir:
            init_command(tmpdir)
            key_path = os.path.join(tmpdir, "keys", "signing.key")
            mode = os.stat(key_path).st_mode & 0o777
            assert mode == 0o600


# ---------------------------------------------------------------------------
# M4: Receipt binds to payment proof
# ---------------------------------------------------------------------------

class TestReceiptPaymentBinding:
    """M4 FIX: Receipt includes hash of payment proof."""

    def test_receipt_has_payment_hash(self, client_with_app):
        """Paid request receipt includes payment_hash field."""
        client = client_with_app
        resp = client.get("/v1/chat", headers={"X-Payment": "test-proof-1234567890"})
        assert resp.status_code == 200
        receipt = resp.json()["receipt"]
        assert "payment_hash" in receipt
        assert receipt["payment_hash"].startswith("sha256:")
        assert len(receipt["payment_hash"]) == 71  # "sha256:" + 64 hex chars

    def test_receipt_without_payment_has_no_hash(self):
        """Receipt built without payment_proof has no payment_hash."""
        from x402_gateway.receipt.engine import build_receipt
        receipt = build_receipt(
            resource="https://example.com/v1/chat",
            meter={"tier": 0, "source": "otel_span",
                   "input_tokens": 0, "output_tokens": 0, "tool_calls": 0},
            amount="0.01000000",
            currency="USD",
        )
        assert "payment_hash" not in receipt


# ---------------------------------------------------------------------------
# L5: Algorithm field validation in verify_receipt
# ---------------------------------------------------------------------------

class TestAlgorithmValidation:
    """L5 FIX: verify_receipt checks algorithm field matches verifier."""

    def test_algorithm_mismatch_rejected(self, ed25519_signer, ed25519_keypair):
        """Receipt with wrong algorithm field fails verification."""
        from x402_gateway.receipt.engine import build_receipt, sign_receipt, verify_receipt
        from x402_gateway.signing import Ed25519Verifier

        receipt = build_receipt(
            resource="https://example.com/v1/chat",
            meter={"tier": 0, "source": "otel_span",
                   "input_tokens": 0, "output_tokens": 0, "tool_calls": 0},
            amount="0.01000000",
            currency="USD",
        )
        signed = sign_receipt(receipt, ed25519_signer)
        # Tamper with the algorithm field
        signed["signature"]["algorithm"] = "hmac-sha256"

        _, vk = ed25519_keypair
        verifier = Ed25519Verifier(vk)
        assert verify_receipt(signed, verifier) is False


# ---------------------------------------------------------------------------
# H7: Server default host
# ---------------------------------------------------------------------------

class TestServerConfig:
    """H7 FIX: Server defaults to 127.0.0.1."""

    def test_default_host_is_localhost(self):
        from x402_gateway.server.config import ServerConfig
        config = ServerConfig()
        assert config.host == "127.0.0.1"

    def test_invalid_max_price_rejected(self):
        """Invalid max_request_price raises validation error."""
        from pydantic import ValidationError
        from x402_gateway.server.config import ServerConfig
        with pytest.raises(ValidationError):
            ServerConfig(max_request_price="NaN")

    def test_negative_max_price_rejected(self):
        from pydantic import ValidationError
        from x402_gateway.server.config import ServerConfig
        with pytest.raises(ValidationError):
            ServerConfig(max_request_price="-5.00")


# ---------------------------------------------------------------------------
# H5: Schema loader path traversal prevention
# ---------------------------------------------------------------------------

class TestSchemaLoaderSecurity:
    """H5 FIX: Schema loader rejects path traversal."""

    def test_path_traversal_rejected(self):
        from x402_gateway.common.schema_loader import load_schema
        with pytest.raises(ValueError, match="escapes"):
            load_schema("../../etc/passwd")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def client_with_app(ed25519_signer, default_pricing_config, healthy_deps):
    """Provides a test client with properly configured gateway app."""
    from x402_gateway.server.app import create_app
    app = create_app(
        signer=ed25519_signer,
        pricing_config=default_pricing_config,
        recipient="0xTestRecipient",
        deps=healthy_deps,
    )
    return TestClient(app)
