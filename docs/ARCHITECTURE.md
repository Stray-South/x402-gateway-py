# x402-gateway Architecture

## What this is

`x402-gateway` is a Python reference implementation of an HTTP 402 payment
gateway for AI API commerce. It wraps an upstream AI service with four
distinct stages — **challenge**, **meter**, **price**, **receipt** — each
defined by its own JSON schema and exposed through a clean function
interface. Each stage is independently testable and replaceable, and
pricing models are pluggable through declarative config files.

The four stages compose into a single request flow: a client makes an
unauthenticated request, the gateway responds with a 402 challenge, the
client re-requests with payment, the gateway forwards to the upstream AI
service, extracts metering data from the OpenTelemetry span, computes
the price from the active pricing config, and issues a signed receipt.

## Request flow

```
Client                Gateway                    Facilitator
  |                     |                            |
  |-- GET /resource --> |                            |
  |<-- 402 Challenge -- |                            |
  |                     |                            |
  |-- GET + payment --> |                            |
  |                     |-- validate payment ------> |
  |                     |<-- payment valid --------- |
  |                     |                            |
  |                     |-- meter (OTel span) ---    |
  |                     |-- price (flat+token) --    |
  |                     |-- sign receipt (JCS) --    |
  |                     |                            |
  |<-- 200 + receipt -- |-- settle ----------------> |
```

## The four stages

### 1. challenge

Builds the 402 challenge body. Tells the client what the price is, what
payment schemes are accepted, and what extensions the resource supports.

```python
def build_challenge(
    resource: str,
    pricing_config: dict,
    *,
    accepts: list[dict] | None = None,
) -> dict
```

Returns a dict conforming to `schemas/challenge_402.schema.json`.

### 2. meter

Extracts metering data from OpenTelemetry `gen_ai.*` span attributes and
returns a structured meter object. Tier 0 returns token counts only;
Tier 1 also includes the model identifier and tool-call count.

```python
def extract_meter(
    otel_attributes: dict,
    *,
    fallback_source: str = "otel_span",
) -> dict
```

Returns a dict conforming to `schemas/receipt_v1.schema.json#/properties/meter`.

### 3. pricing

Calculates the exact price from the meter and a pricing config. The
default model `flat+token@v0` computes:

```
price = flat_fee
      + (input_tokens  * input_price_per_token)
      + (output_tokens * output_price_per_token)
      + (tool_calls    * tool_call_price)
```

Decimal arithmetic, `ROUND_HALF_UP`, eight decimal places.

```python
def calculate_price(
    meter: dict,
    pricing_config: dict,
) -> str  # decimal string
```

### 4. receipt

Builds a receipt and signs it with Ed25519 over the JCS-canonicalized
(RFC 8785) body. The `signature` field is excluded from the canonical
form before signing so verification is deterministic regardless of JSON
key ordering.

```python
def build_receipt(
    *,
    resource: str,
    meter: dict,
    amount: str,
    currency: str,
    pricing_model_id: str = "flat+token@v0",
    signer: Signer | None = None,
) -> dict
```

Returns a dict conforming to `schemas/receipt_v1.schema.json`.

## Schemas as source of truth

Schemas in `schemas/` are canonical. Tests validate module output against
them; implementation conforms to them. The build order is **schema →
test → code**: change the schema first, update tests to match, then
update code.

| File | Purpose |
|------|---------|
| `receipt_v1.schema.json`            | Receipt canonical shape |
| `challenge_402.schema.json`         | 402 challenge with extension slot |
| `otel_contract.schema.json`         | OTel `gen_ai.*` tier contract |
| `pricing_flat_token_v0.schema.json` | Pricing model config + test vectors |

All schemas use `additionalProperties: false` on locked objects so
unknown fields fail validation rather than silently passing through.

## Failure modes (E1000+)

Error codes live in the `E1000` range. Two principles govern dispatch:
**payment-critical paths fail closed**, **enrichment paths degrade
gracefully**.

| Code  | Failure | Behavior |
|-------|---------|----------|
| E1000 | Bad request / invalid input | 400 |
| E1001 | Schema validation failure | 400 |
| E1002 | Pricing calculation error | 500 |
| E1003 | Receipt signing failure | 500 |
| E1004 | JCS canonicalization failure | 500 |
| E1005 | OTel span extraction failure | degrade to `server_observed` |
| E1006 | Idempotency store unavailable | fail closed → 503 |
| E1007 | Facilitator unavailable (exact) | fail closed → 503 |
| E1008 | Signing key unavailable | fail closed → 500 |
| E1009 | Meter tier insufficient | 400 |
| E1010 | Challenge generation failure | 500 |
| E1011 | Spending cap exceeded | 402 |
| E1012 | Price ceiling exceeded | 402 |
| E1013 | Anomaly detected | 402 |
| E1014 | Rate change violates 24h notice | 400 |
| E1015 | Rate change exceeds 2x cap | 400 |
| E1016 | Signature verification failed | 400 |
| E1017 | Receipt verification failed | 400 |

`gateway/engine.py` implements the dispatch as a `GatewayDependencies`
container so each dependency's availability is unit-testable without
mocking external services.

## Relationship to cognitive-meter

Receipts produced by this gateway use the same receipt format as the
[cognitive-meter](https://github.com/Stray-South/cognitive-meter-public)
spec — Ed25519 signatures, JCS canonicalization, `spec_version =
"receipt-v1"`. Any cognitive-meter verifier, in any language, can verify
receipts issued by this gateway. The `cognitive-meter` repo holds the
language-neutral schema and a Python reference implementation of the
verifier; the
[cognitive-meter-verify](https://github.com/Stray-South/cognitive-meter-verify)
repo provides a zero-dependency browser demo of the verification chain.

This gateway is the **production side** of that loop: it issues the
receipts. `cognitive-meter` is the **audit side**: it verifies them.

## Out of scope

By design, this gateway does not handle:

- **On-chain settlement.** Delegated to a facilitator (e.g., Coinbase
  CDP). The gateway calls the facilitator to validate payment proofs and
  to settle; it never moves funds itself.
- **Agent identity.** Delegated to DID-based identity systems. The
  gateway treats the payment-bearing party as opaque.
- **Wallet management.** No key custody, no balance tracking, no user
  accounts. The gateway is stateless apart from idempotency.
