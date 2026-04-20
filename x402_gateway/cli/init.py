"""
CLI: x402 init

Generate initial project scaffold:
1. pricing.yaml (template with default rates)
2. keys/ directory with Ed25519 keypair
3. Sample .gitignore additions
"""

from __future__ import annotations

import os

PRICING_YAML_TEMPLATE = """\
# x402-gateway Operator Pricing Configuration
# Rates in "per 1K tokens" for human readability.

version: "0.1.0"
currency: USD

default:
  flat_fee: "0.01"
  input_price_per_1k: "3.00"
  output_price_per_1k: "15.00"
  tool_call_price: "0.005"

# Per-model overrides (keyed by gen_ai.request.model)
models: {}
"""


def init_command(directory: str = ".") -> int:
    """Initialize a gateway project directory. Returns exit code."""
    target = os.path.abspath(directory)

    # Create pricing.yaml
    pricing_path = os.path.join(target, "pricing.yaml")
    if os.path.exists(pricing_path):
        print(f"Skipping: {pricing_path} already exists")
    else:
        with open(pricing_path, "w") as f:
            f.write(PRICING_YAML_TEMPLATE)
        print(f"Created: {pricing_path}")

    # Create keys directory with Ed25519 keypair
    keys_dir = os.path.join(target, "keys")
    os.makedirs(keys_dir, exist_ok=True)

    signing_key_path = os.path.join(keys_dir, "signing.key")
    verify_key_path = os.path.join(keys_dir, "verify.pub")

    if os.path.exists(signing_key_path):
        print(f"Skipping: {signing_key_path} already exists")
    else:
        from x402_gateway.signing.keys import generate_ed25519_keypair
        sk, vk = generate_ed25519_keypair()

        # H5 FIX: Create file with restrictive permissions atomically
        # to avoid TOCTOU race where key is briefly world-readable
        fd = os.open(signing_key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, bytes(sk))
        finally:
            os.close(fd)
        print(f"Created: {signing_key_path} (private key, mode 0600)")

        with open(verify_key_path, "wb") as f:
            f.write(bytes(vk))
        print(f"Created: {verify_key_path} (public key)")

    print("\nDone. Next steps:")
    print("  1. Edit pricing.yaml with your rates")
    print("  2. Start the server: x402 serve (coming in v0.2)")
    print("  3. Verify receipts: x402 verify <receipt.json> --key-file keys/verify.pub")
    return 0
