# Schema Notes

## Philosophy

Schemas in this directory are the **canonical source of truth** for the x402-gateway.
Everything else — tests, implementation, documentation — derives from these schemas.

**Option B build order:** schema → test → code.

If a schema changes, tests must change first. If tests change, code changes to match.
Never change code without updating the schema and tests first.

## Versioning Policy

- Schema `$id` URIs use the pattern: `https://x402-gateway.stray-south.com/schemas/<name>.json`
- Receipt schema version is tracked via `spec_version` field (currently `"receipt-v1"`)
- Pricing model version is tracked via `model_version` field in config
- Schema files are named `<name>.schema.json` following JSON Schema convention

## Schema Inventory

| File | Purpose | Locked? |
|------|---------|---------|
| `receipt_v1.schema.json` | Cognitive receipt canonical shape | Yes (D13) |
| `challenge_402.schema.json` | 402 challenge with cognitive_meter extension | Yes (MVP) |
| `otel_contract.schema.json` | OTel gen_ai.* tier contract | Yes (D6) |
| `pricing_flat_token_v0.schema.json` | Pricing model config with test vectors | Yes (D13) |

## Key Design Decisions

### Decimal Strings (not floats)
All monetary values are decimal strings (`"0.01000000"`) to avoid floating-point
representation errors. The pricing engine uses Python `Decimal` with `ROUND_HALF_UP`
to 8 decimal places. This decision is locked per D13.

### Meter Tiers
- **Tier 0:** Token counts only (universal, works with any OTel-instrumented AI backend)
- **Tier 1:** Tokens + model + tool_calls (requires gen_ai.request.model attribute)
- **Tier 2:** Optional upstream enrichment carried in `meter.enrichment` — absent when the enrichment service is unavailable

Absent data degrades pricing, never inflates it (D6). When the enrichment
service is unavailable, the receipt contains Tier 0/1 only with
`meter.enrichment` absent.

### Receipt Signing
Receipts are signed using JCS (RFC 8785) canonicalization. The `signature` field
is excluded from the canonical form before signing. This ensures deterministic
signature computation regardless of JSON key ordering.

### Cognitive Meter Extension
The 402 challenge includes `extensions.cognitive_meter` to signal that this
service provides cognitively metered, signed receipts. This is the discovery
signal that differentiates cognitively metered services in the x402 ecosystem.

## Bundled Schema Artifact

For validators that don't support `$ref`, a bundled x402 schema artifact
should be generated that inlines all references. This is a Phase 2 deliverable.
