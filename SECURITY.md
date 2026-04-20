# Security Policy

`x402-gateway` issues cryptographically signed receipts that other parties
rely on for billing, audit, and verification. Flaws in the signature scheme,
schema, payment validation, or failure-mode dispatch would compromise the
trust model.

## Reporting a vulnerability

Please report privately if you identify:

- An issue with the signature scheme (Ed25519 usage, key rotation, JCS canonicalization inputs).
- A way a receipt could verify successfully while misrepresenting the metered operation.
- A way to bypass payment validation, the idempotency store, or the rate-change cap.
- A failure mode that should fail closed but degrades silently (or vice versa).
- A schema ambiguity that could let two implementations believe they interoperate when they don't.

How to report:

- **Email** — `ljfreeman83@gmail.com` with `[SECURITY: x402-gateway]` in the subject.
- **Response time** — acknowledgment within two business days, triage within five.

Do not open public GitHub issues for security topics.

## What's in scope

- Schemas under `schemas/` and the invariants documented in `docs/ARCHITECTURE.md`.
- The Python reference implementation under `x402_gateway/`.
- Failure-mode dispatch behavior (D12 table) in `gateway/engine.py`.

Out of scope — welcome as normal issues:

- General feedback on naming, ergonomics, or performance.
- Feature requests.

## Disclosure

Fixes that change schema or wire format get a version bump per the
versioning policy in `schemas/SCHEMA_NOTES.md`. Reporters are credited on
release notes unless they request otherwise.
