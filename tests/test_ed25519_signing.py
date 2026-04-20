"""
Ed25519 Signing Tests.

Validates Ed25519 signing/verification, hash format, Signer abstraction,
and backward compatibility with HMAC-SHA256 legacy path.
"""

from __future__ import annotations

import base64

import pytest


class TestEd25519Signing:
    """Ed25519 signing via the Signer abstraction."""

    def test_ed25519_sign_verify_roundtrip(self, ed25519_signer):
        """Sign data, verify succeeds."""
        from x402_gateway.receipt import build_receipt, sign_receipt, verify_receipt
        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 1, "source": "otel_span",
                   "input_tokens": 1000, "output_tokens": 500, "tool_calls": 2},
            amount="0.03050000",
            currency="USD",
        )
        signed = sign_receipt(receipt, ed25519_signer)
        assert signed["signature"]["algorithm"] == "ed25519"
        assert signed["signature"]["key_id"] != ""
        assert signed["signature"]["value"] != ""
        assert verify_receipt(signed, ed25519_signer)

    def test_ed25519_different_data_different_sig(self, ed25519_signer):
        """Different receipt content produces different signatures."""
        from x402_gateway.receipt import sign_receipt
        base = {
            "receipt_id": "test-id",
            "spec_version": "receipt-v1",
            "timestamp": "2026-03-02T12:00:00+00:00",
            "resource": "https://example.com",
            "meter": {"tier": 0, "source": "otel_span"},
            "pricing": {"model_id": "flat+token@v0", "model_version": "0.1.0"},
            "currency": "USD",
        }
        signed_a = sign_receipt({**base, "amount": "0.01000000"}, ed25519_signer)
        signed_b = sign_receipt({**base, "amount": "0.02000000"}, ed25519_signer)
        assert signed_a["signature"]["value"] != signed_b["signature"]["value"]

    def test_ed25519_tampered_data_fails_verify(self, ed25519_signer):
        """Modified data after signing causes verification failure."""
        from x402_gateway.receipt import build_receipt, sign_receipt, verify_receipt
        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 0, "source": "otel_span",
                   "input_tokens": 0, "output_tokens": 0, "tool_calls": 0},
            amount="0.01000000",
            currency="USD",
        )
        signed = sign_receipt(receipt, ed25519_signer)
        # Tamper with the amount
        signed["amount"] = "999.00000000"
        assert not verify_receipt(signed, ed25519_signer)

    def test_ed25519_tampered_sig_fails_verify(self, ed25519_signer):
        """Modified signature causes verification failure."""
        from x402_gateway.receipt import build_receipt, sign_receipt, verify_receipt
        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 0, "source": "otel_span",
                   "input_tokens": 0, "output_tokens": 0, "tool_calls": 0},
            amount="0.01000000",
            currency="USD",
        )
        signed = sign_receipt(receipt, ed25519_signer)
        # Tamper with the signature value
        raw = base64.b64decode(signed["signature"]["value"])
        tampered = bytes([b ^ 0xFF for b in raw[:4]]) + raw[4:]
        signed["signature"]["value"] = base64.b64encode(tampered).decode("ascii")
        assert not verify_receipt(signed, ed25519_signer)

    def test_ed25519_hash_format_sha256_prefix(self, ed25519_signer):
        """The signing pipeline hashes canonical bytes as sha256:<hex>."""
        from x402_gateway.signing.engine import _hash_canonical
        data = b'{"amount":"0.01000000","currency":"USD"}'
        result = _hash_canonical(data)
        assert result.startswith("sha256:")
        # hex part should be 64 chars (256 bits)
        hex_part = result.split(":", 1)[1]
        assert len(hex_part) == 64
        assert all(c in "0123456789abcdef" for c in hex_part)

    def test_hmac_signer_still_works(self, hmac_signer):
        """HMAC-SHA256 path via Signer abstraction still functions."""
        from x402_gateway.receipt import build_receipt, sign_receipt, verify_receipt
        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 0, "source": "otel_span",
                   "input_tokens": 100, "output_tokens": 50, "tool_calls": 0},
            amount="0.01045000",
            currency="USD",
        )
        signed = sign_receipt(receipt, hmac_signer)
        assert signed["signature"]["algorithm"] == "hmac-sha256"
        assert verify_receipt(signed, hmac_signer)

    def test_jcs_determinism_with_ed25519(self, ed25519_signer):
        """Same receipt signed twice with Ed25519 produces same signature."""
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
        signed_a = sign_receipt(dict(receipt_body), ed25519_signer)
        signed_b = sign_receipt(dict(receipt_body), ed25519_signer)
        assert signed_a["signature"]["value"] == signed_b["signature"]["value"]

    def test_verify_receipt_with_verifier_only(self, ed25519_keypair):
        """verify_receipt works with Ed25519Verifier (no signing key)."""
        from nacl.signing import SigningKey
        from x402_gateway.receipt import build_receipt, sign_receipt, verify_receipt
        from x402_gateway.signing import Ed25519Signer, key_id_from_verify_key
        from x402_gateway.signing.engine import Ed25519Verifier

        sk, vk = ed25519_keypair
        kid = key_id_from_verify_key(vk)
        signer = Ed25519Signer(sk, key_id=kid)

        receipt = build_receipt(
            resource="https://api.example.com/v1/chat",
            meter={"tier": 0, "source": "otel_span",
                   "input_tokens": 0, "output_tokens": 0, "tool_calls": 0},
            amount="0.01000000",
            currency="USD",
        )
        signed = sign_receipt(receipt, signer)

        # Verify using only the public key (verifier, no signing key)
        verifier = Ed25519Verifier(vk)
        assert verify_receipt(signed, verifier)


class TestKeyGeneration:
    """Key generation and JWK export utilities."""

    def test_generate_keypair(self):
        """generate_ed25519_keypair returns a valid keypair."""
        from x402_gateway.signing import generate_ed25519_keypair
        sk, vk = generate_ed25519_keypair()
        # Sign and verify a test message
        signed = sk.sign(b"test message")
        vk.verify(signed)

    def test_key_id_deterministic(self, ed25519_keypair):
        """Same public key always produces same key_id."""
        from x402_gateway.signing import key_id_from_verify_key
        _, vk = ed25519_keypair
        kid_a = key_id_from_verify_key(vk)
        kid_b = key_id_from_verify_key(vk)
        assert kid_a == kid_b
        assert len(kid_a) == 32  # L4 FIX: 128-bit key_id (was 64-bit)

    def test_jwk_export_format(self, ed25519_keypair):
        """JWK export has correct OKP/Ed25519 fields."""
        from x402_gateway.signing import export_verify_key_jwk, key_id_from_verify_key
        _, vk = ed25519_keypair
        kid = key_id_from_verify_key(vk)
        jwk = export_verify_key_jwk(vk, key_id=kid)
        assert jwk["kty"] == "OKP"
        assert jwk["crv"] == "Ed25519"
        assert jwk["use"] == "sig"
        assert jwk["alg"] == "EdDSA"
        assert jwk["kid"] == kid
        assert "x" in jwk


class TestGatewayWithSigner:
    """Gateway process_request works with the new signer parameter."""

    def test_gateway_with_ed25519_signer(
        self, ed25519_signer, healthy_deps, tier_1_span, default_pricing_config,
    ):
        """process_request accepts a Signer and produces a signed receipt."""
        from x402_gateway.gateway import process_request
        result = process_request(
            resource="https://api.example.com/v1/chat",
            otel_attributes=tier_1_span,
            pricing_config=default_pricing_config,
            deps=healthy_deps,
            signer=ed25519_signer,
        )
        assert result["meta"]["http_status"] == 200
        receipt = result["body"]
        assert receipt["signature"]["algorithm"] == "ed25519"
        assert receipt["signature"]["value"] != ""

    def test_gateway_signer_receipt_verifies(
        self, ed25519_signer, healthy_deps, tier_1_span, default_pricing_config,
    ):
        """Receipt from gateway with signer can be verified."""
        from x402_gateway.gateway import process_request
        from x402_gateway.receipt import verify_receipt
        result = process_request(
            resource="https://api.example.com/v1/chat",
            otel_attributes=tier_1_span,
            pricing_config=default_pricing_config,
            deps=healthy_deps,
            signer=ed25519_signer,
        )
        receipt = result["body"]
        assert verify_receipt(receipt, ed25519_signer)
