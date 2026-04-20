"""
CLI Entry Point: x402

Subcommands:
  verify <receipt.json> [--key-file <path>]  — Offline receipt verification
  init [--dir <path>]                        — Generate project scaffold
"""

from __future__ import annotations

import argparse
import sys


def main(args=None) -> int:
    parser = argparse.ArgumentParser(
        prog="x402",
        description="x402 Cognitive Receipt Gateway CLI",
    )
    subparsers = parser.add_subparsers(dest="command")

    # verify subcommand
    verify_parser = subparsers.add_parser("verify", help="Verify a receipt offline")
    verify_parser.add_argument("receipt", help="Path to receipt JSON file")
    verify_parser.add_argument("--key-file", help="Path to Ed25519 public key file")

    # init subcommand
    init_parser = subparsers.add_parser("init", help="Initialize a gateway project")
    init_parser.add_argument("--dir", default=".", help="Target directory")

    parsed = parser.parse_args(args)

    if parsed.command == "verify":
        from x402_gateway.cli.verify import verify_command
        return verify_command(parsed.receipt, key_file=parsed.key_file)
    elif parsed.command == "init":
        from x402_gateway.cli.init import init_command
        return init_command(parsed.dir)
    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())
