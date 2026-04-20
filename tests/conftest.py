"""
Shared pytest fixtures for x402-gateway test suite.

Provides pricing configs, OTel span data, signing keys,
and gateway dependency mocks.
"""

from __future__ import annotations

import copy
import json
import os

import pytest

from tests.fixtures.pricing_configs import (
    DEFAULT_PRICING_CONFIG,
    ZERO_FEE_PRICING_CONFIG,
)
from tests.fixtures.otel_spans import (
    TIER_0_SPAN,
    TIER_1_SPAN,
    EMPTY_SPAN,
)
from tests.fixtures.receipts import (
    KNOWN_GOOD_RECEIPT,
)


# ---------------------------------------------------------------------------
# Artifact directory
# ---------------------------------------------------------------------------
ARTIFACTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "artifacts")


@pytest.fixture(scope="session", autouse=True)
def ensure_artifacts_dir():
    """Ensure the artifacts directory exists before any tests run."""
    os.makedirs(ARTIFACTS_DIR, exist_ok=True)


# ---------------------------------------------------------------------------
# Pricing config fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def default_pricing_config():
    """Standard flat+token@v0 pricing config with test vectors."""
    return copy.deepcopy(DEFAULT_PRICING_CONFIG)


@pytest.fixture
def zero_fee_pricing_config():
    """Pricing config with flat_fee=0 for isolation testing."""
    return copy.deepcopy(ZERO_FEE_PRICING_CONFIG)


# ---------------------------------------------------------------------------
# OTel span fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def tier_0_span():
    """Minimal Tier 0 OTel span (token counts only)."""
    return dict(TIER_0_SPAN)


@pytest.fixture
def tier_1_span():
    """Full Tier 1 OTel span (tokens + model + tool_calls)."""
    return dict(TIER_1_SPAN)


@pytest.fixture
def empty_span():
    """Empty OTel span (no gen_ai.* attributes)."""
    return dict(EMPTY_SPAN)


# ---------------------------------------------------------------------------
# Signing key fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def signing_key():
    """Test signing key (32 bytes, deterministic for test reproducibility)."""
    return b"x402-test-key-00000000000000000"  # exactly 32 bytes


@pytest.fixture
def key_id():
    """Test key identifier."""
    return "test-key-001"


# ---------------------------------------------------------------------------
# Ed25519 signing fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def ed25519_keypair():
    """Deterministic Ed25519 keypair for test reproducibility."""
    from nacl.signing import SigningKey
    # Use a fixed seed for deterministic keys across test runs
    seed = b"\x00" * 31 + b"\x01"  # deterministic 32-byte seed
    sk = SigningKey(seed)
    return sk, sk.verify_key


@pytest.fixture
def ed25519_signer(ed25519_keypair):
    """Ed25519Signer instance with test keypair."""
    from x402_gateway.signing import Ed25519Signer, key_id_from_verify_key
    sk, vk = ed25519_keypair
    kid = key_id_from_verify_key(vk)
    return Ed25519Signer(sk, key_id=kid)


@pytest.fixture
def hmac_signer(signing_key, key_id):
    """HmacSha256Signer instance wrapping the legacy test key."""
    from x402_gateway.signing import HmacSha256Signer
    return HmacSha256Signer(signing_key, key_id=key_id)


# ---------------------------------------------------------------------------
# Gateway dependency fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def healthy_deps():
    """All dependencies available."""
    from x402_gateway.gateway.engine import GatewayDependencies
    return GatewayDependencies()


@pytest.fixture
def deps_no_idempotency():
    """Idempotency store unavailable (D12: fail closed -> 503)."""
    from x402_gateway.gateway.engine import GatewayDependencies
    return GatewayDependencies(idempotency_store_available=False)


@pytest.fixture
def deps_no_facilitator():
    """Facilitator unavailable (D12: fail closed for exact -> 503)."""
    from x402_gateway.gateway.engine import GatewayDependencies
    return GatewayDependencies(facilitator_available=False)


@pytest.fixture
def deps_no_enrichment():
    """Tier 2 enrichment unavailable (D12: degrade gracefully)."""
    from x402_gateway.gateway.engine import GatewayDependencies
    return GatewayDependencies(enrichment_available=False)


@pytest.fixture
def deps_no_signing_key():
    """Signing key unavailable (D12: fail closed -> 500)."""
    from x402_gateway.gateway.engine import GatewayDependencies
    return GatewayDependencies(signing_key_available=False)


@pytest.fixture
def deps_no_otel():
    """OTel collector unavailable (D12: degrade to server_observed)."""
    from x402_gateway.gateway.engine import GatewayDependencies
    return GatewayDependencies(otel_collector_available=False)


# ---------------------------------------------------------------------------
# Schema loader fixture
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def schema_loader():
    """Returns a callable to load JSON schemas by name."""
    from x402_gateway.common.schema_loader import load_schema
    return load_schema


# ---------------------------------------------------------------------------
# Artifact writer
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def artifact_writer():
    """Returns a callable to write JSON artifacts."""
    written = []

    def write(name: str, data):
        path = os.path.join(ARTIFACTS_DIR, name)
        with open(path, "w") as f:
            json.dump(data, f, indent=2, default=str)
        written.append(path)
        return path

    yield write
