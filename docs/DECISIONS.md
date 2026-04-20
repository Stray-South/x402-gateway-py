# x402-gateway Decision Log

## D12: Gateway Failure Mode Table

**Date:** Carry-over from prior session
**Status:** LOCKED

Defines how the gateway behaves when dependencies fail.

| Failure | Behavior | Response |
|---------|----------|----------|
| Idempotency store unavailable | Fail closed. Do not process. | 503 Service Unavailable |
| Facilitator unavailable (settlement) | Fail closed for exact. For upto: issue receipt but defer settlement with `settlement_tx: null`. | 503 (exact) or 202 Accepted (upto, deferred) |
| Tier 2 enrichment unavailable | Degrade gracefully. Process Tier 0/1 only; `meter.enrichment` absent; token-only pricing. | 200 with Tier 0/1 receipt |
| Signing key unavailable | Fail closed. Cannot issue valid receipt. | 500 Internal Server Error |
| OTel collector unavailable | Degrade gracefully. Use local measurement with `meter.source = "server_observed"`. | 200 with locally-metered receipt |

**Principle:** Payment-critical paths fail closed; enrichment paths degrade.

---

## D13: Pricing Model Config Schema (flat+token@v0)

**Date:** Carry-over from prior session
**Status:** LOCKED

Defines the pricing calculation model and its config schema.

- **Model ID:** `flat+token@v0`
- **Algorithm:** `price = flat_fee + (input_tokens * input_price_per_token) + (output_tokens * output_price_per_token) + (tool_calls * tool_call_price)`
- **Arithmetic:** Python `Decimal`, `ROUND_HALF_UP`, 8 decimal places
- **All price parameters** are decimal strings
- **Config must include** `description` field (normative algorithm text)
- **Config must include** `test_vectors` array with mandatory empty-meter edge case
- **Schema:** `schemas/pricing_flat_token_v0.schema.json`

### Pricing Model Registry

The `description` field in the pricing config is normative documentation — not executable
code, but required for audit and implementation clarity. The registry format anticipates
multiple pricing models by ID (`flat+token@v0`, future models), each with their own
schema and algorithm description.

### Empty Meter Test Vector (Mandatory)

Every pricing model config MUST include a test vector with 0 input tokens, 0 output
tokens, and 0 tool calls. For `flat+token@v0`, this must produce `expected_price == flat_fee`.
This is the first red flag if someone breaks the formula.

---

## D14: Option B Scaffold Strategy

**Date:** 2026-03-02
**Status:** ACTIVE

Scaffold follows "schemas first, conformance tests second, implementation third."

1. JSON schemas in `schemas/` are the canonical source of truth
2. Tests validate against schemas and are written as failing stubs (red)
3. Module stubs in `x402_gateway/` raise `NotImplementedError`
4. Implementation phase makes tests green one module at a time
