"""Known-good receipt fixtures for schema conformance testing."""

KNOWN_GOOD_RECEIPT = {
    "receipt_id": "550e8400-e29b-41d4-a716-446655440000",
    "spec_version": "receipt-v1",
    "timestamp": "2026-03-02T12:00:00+00:00",
    "resource": "https://api.example.com/v1/chat/completions",
    "meter": {
        "tier": 1,
        "source": "otel_span",
        "input_tokens": 1000,
        "output_tokens": 500,
        "tool_calls": 2,
        "model": "claude-sonnet-4-20250514",
    },
    "pricing": {
        "model_id": "flat+token@v0",
        "model_version": "0.1.0",
    },
    "amount": "0.03050000",
    "currency": "USD",
    "signature": {
        "algorithm": "hmac-sha256",
        "key_id": "test-key-001",
        "value": "PLACEHOLDER_BASE64_SIGNATURE",
    },
}

KNOWN_GOOD_RECEIPT_WITH_ENRICHMENT = {
    **KNOWN_GOOD_RECEIPT,
    "receipt_id": "550e8400-e29b-41d4-a716-446655440001",
    "meter": {
        **KNOWN_GOOD_RECEIPT["meter"],
        "enrichment": {
            "label": "example",
            "score": 0.5,
        },
    },
}

KNOWN_GOOD_RECEIPT_DEGRADED = {
    **KNOWN_GOOD_RECEIPT,
    "receipt_id": "550e8400-e29b-41d4-a716-446655440002",
    "meter": {
        "tier": 0,
        "source": "server_observed",
        "input_tokens": 1000,
        "output_tokens": 500,
        "tool_calls": 0,
    },
}
