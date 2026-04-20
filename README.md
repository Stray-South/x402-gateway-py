# x402-gateway

HTTP 402 payment gateway for AI services. Challenge → meter → price → receipt,
with cryptographically signed receipts compatible with the cognitive-meter
spec.

## What it does

Wrap an AI API endpoint with this gateway. On first request, the gateway
returns a `402 Payment Required` with a challenge describing the price and
payment terms. On payment-bearing requests, the gateway:

1. Validates the payment envelope
2. Forwards the request to your upstream AI service
3. Extracts metering data from the OpenTelemetry span
4. Computes the exact price from your pricing config
5. Issues a signed receipt (Ed25519 + SHA-256 hash chain)

The receipt format is the [cognitive-meter](https://github.com/Stray-South/cognitive-meter-public)
receipt v1 — verifiable by any cognitive-meter verifier, in any language.

## Architecture

The gateway is composed as four stages, each with a clean interface:

- **challenge** — `build_challenge(resource, pricing_config) → 402 body`
- **meter** — `extract_meter(otel_span) → MeterResult` (Tier 0 / 1)
- **pricing** — `calculate_price(meter, config) → Decimal string`
- **receipt** — `build_receipt(meter, price, ...) → signed receipt`

Each stage is independently testable, independently replaceable, and has
its own JSON schema. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start

Install:

```bash
pip install -e ".[dev,server,client]"
```

Initialize a pricing config:

```bash
x402 init --out pricing.yaml
```

Run a minimal gateway server (FastAPI):

```python
from fastapi import FastAPI
from x402_gateway.server import build_gateway_app
from x402_gateway.pricing.config import load_pricing_config

pricing = load_pricing_config("pricing.yaml")
app: FastAPI = build_gateway_app(
    upstream_url="https://api.example.com/v1/chat/completions",
    pricing_config=pricing,
)
```

Make a paid request from the client:

```python
from x402_gateway.client import paid_fetch

receipt, body = paid_fetch(
    url="http://localhost:8000/v1/chat/completions",
    payload={"model": "claude-sonnet-4-20250514", "messages": [...]},
    wallet=my_wallet,
)
print(receipt["amount"], receipt["currency"])  # "0.03050000" "USD"
```

Verify a receipt offline:

```bash
x402 verify --receipt receipt.json --pubkey verify-key.b64
```

## Schemas

Schemas are the source of truth. Four schemas in `schemas/`:

- `challenge_402.schema.json`
- `otel_contract.schema.json`
- `pricing_flat_token_v0.schema.json`
- `receipt_v1.schema.json`

Tests validate module output against the schemas; implementation conforms
to them. See [schemas/SCHEMA_NOTES.md](schemas/SCHEMA_NOTES.md).

## Failure modes

Error code range `E1000`–`E1999`. Two principles: **payment-critical
paths fail closed**, **enrichment paths degrade gracefully**. Full table
in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Related work

- [cognitive-meter](https://github.com/Stray-South/cognitive-meter-public)
  — receipt spec and Python reference implementation.
- [cognitive-meter-verify](https://github.com/Stray-South/cognitive-meter-verify)
  — browser demo for receipt verification.

## License

Apache 2.0
