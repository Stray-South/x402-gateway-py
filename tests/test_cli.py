"""
CLI Tests.

Tests for x402 verify and x402 init commands.
"""

from __future__ import annotations

import json
import os
import tempfile

import pytest


class TestCLIVerify:
    """x402 verify command."""

    def test_verify_valid_receipt(self, ed25519_signer, ed25519_keypair):
        """Verify a valid signed receipt exits 0."""
        from x402_gateway.cli.verify import verify_command
        from x402_gateway.receipt import build_receipt, sign_receipt

        receipt = build_receipt(
            resource="https://example.com/v1/chat",
            meter={"tier": 0, "source": "otel_span",
                   "input_tokens": 0, "output_tokens": 0, "tool_calls": 0},
            amount="0.01000000",
            currency="USD",
        )
        signed = sign_receipt(receipt, ed25519_signer)

        _, vk = ed25519_keypair

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(signed, f)
            receipt_path = f.name

        key_path = receipt_path + ".pub"
        with open(key_path, "wb") as f:
            f.write(bytes(vk))

        try:
            result = verify_command(receipt_path, key_file=key_path)
            assert result == 0
        finally:
            os.unlink(receipt_path)
            os.unlink(key_path)

    def test_verify_tampered_receipt(self, ed25519_signer, ed25519_keypair):
        """Tampered receipt fails verification (exit 1)."""
        from x402_gateway.cli.verify import verify_command
        from x402_gateway.receipt import build_receipt, sign_receipt

        receipt = build_receipt(
            resource="https://example.com/v1/chat",
            meter={"tier": 0, "source": "otel_span",
                   "input_tokens": 0, "output_tokens": 0, "tool_calls": 0},
            amount="0.01000000",
            currency="USD",
        )
        signed = sign_receipt(receipt, ed25519_signer)
        signed["amount"] = "999.00000000"  # Tamper

        _, vk = ed25519_keypair

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(signed, f)
            receipt_path = f.name

        key_path = receipt_path + ".pub"
        with open(key_path, "wb") as f:
            f.write(bytes(vk))

        try:
            result = verify_command(receipt_path, key_file=key_path)
            assert result == 1
        finally:
            os.unlink(receipt_path)
            os.unlink(key_path)

    def test_verify_missing_file(self):
        """Missing receipt file exits 2."""
        from x402_gateway.cli.verify import verify_command
        result = verify_command("/nonexistent/receipt.json")
        assert result == 2

    def test_verify_without_key(self, ed25519_signer):
        """Verify without key file returns exit 3 (unverified, distinct from valid)."""
        from x402_gateway.cli.verify import verify_command
        from x402_gateway.receipt import build_receipt, sign_receipt

        receipt = build_receipt(
            resource="https://example.com/v1/chat",
            meter={"tier": 0, "source": "otel_span",
                   "input_tokens": 0, "output_tokens": 0, "tool_calls": 0},
            amount="0.01000000",
            currency="USD",
        )
        signed = sign_receipt(receipt, ed25519_signer)

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(signed, f)
            receipt_path = f.name

        try:
            result = verify_command(receipt_path)
            assert result == 3  # L1 FIX: 3 = unverified (no key), 0 = valid, 1 = invalid
        finally:
            os.unlink(receipt_path)


class TestCLIInit:
    """x402 init command."""

    def test_init_creates_pricing_yaml(self):
        from x402_gateway.cli.init import init_command
        with tempfile.TemporaryDirectory() as tmpdir:
            result = init_command(tmpdir)
            assert result == 0
            assert os.path.exists(os.path.join(tmpdir, "pricing.yaml"))

    def test_init_creates_keypair(self):
        from x402_gateway.cli.init import init_command
        with tempfile.TemporaryDirectory() as tmpdir:
            result = init_command(tmpdir)
            assert result == 0
            assert os.path.exists(os.path.join(tmpdir, "keys", "signing.key"))
            assert os.path.exists(os.path.join(tmpdir, "keys", "verify.pub"))
            # Verify key is 32 bytes (Ed25519 public key)
            with open(os.path.join(tmpdir, "keys", "verify.pub"), "rb") as f:
                assert len(f.read()) == 32

    def test_init_does_not_overwrite(self):
        from x402_gateway.cli.init import init_command
        with tempfile.TemporaryDirectory() as tmpdir:
            # First init
            init_command(tmpdir)
            # Read original key
            with open(os.path.join(tmpdir, "keys", "signing.key"), "rb") as f:
                original_key = f.read()
            # Second init should not overwrite
            init_command(tmpdir)
            with open(os.path.join(tmpdir, "keys", "signing.key"), "rb") as f:
                assert f.read() == original_key


class TestCLIMain:
    """x402 main entry point."""

    def test_no_args_shows_help(self, capsys):
        from x402_gateway.cli.main import main
        result = main([])
        assert result == 0
