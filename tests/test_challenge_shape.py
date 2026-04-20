"""
MVP Gate Test 5: 402 Challenge Shape.

Validates that build_challenge() produces output conforming to
challenge_402.schema.json, including the extensions.cognitive_meter
canonical shape.

Schema: schemas/challenge_402.schema.json
"""

from __future__ import annotations

import pytest

from tests.helpers.schema_validator import validate_against_schema
from tests.helpers.assertions import assert_valid_challenge


@pytest.mark.mvp_gate
class TestChallengeShape:
    """Gate 5: 402 challenge must include cognitive_meter extension."""

    def test_challenge_has_all_required_fields(self, default_pricing_config):
        """Every required field in schema must be present."""
        from x402_gateway.challenge import build_challenge
        challenge = build_challenge(
            resource="https://api.example.com/v1/chat",
            pricing_config=default_pricing_config,
            recipient="0x1234567890abcdef1234567890abcdef12345678",
        )
        assert_valid_challenge(challenge)

    def test_challenge_has_cognitive_meter_extension(self, default_pricing_config):
        """extensions.cognitive_meter must be present with pricing_model."""
        from x402_gateway.challenge import build_challenge
        challenge = build_challenge(
            resource="https://api.example.com/v1/chat",
            pricing_config=default_pricing_config,
            recipient="0x1234567890abcdef1234567890abcdef12345678",
        )
        cm = challenge["extensions"]["cognitive_meter"]
        assert cm["pricing_model"] == "flat+token@v0"
        assert cm["receipt_signed"] is True

    def test_challenge_validates_against_json_schema(self, default_pricing_config):
        """Challenge must pass full JSON Schema validation."""
        from x402_gateway.challenge import build_challenge
        challenge = build_challenge(
            resource="https://api.example.com/v1/chat",
            pricing_config=default_pricing_config,
            recipient="0x1234567890abcdef1234567890abcdef12345678",
        )
        validate_against_schema(challenge, "challenge_402.schema.json")

    def test_challenge_meter_tiers_present(self, default_pricing_config):
        """cognitive_meter must advertise supported meter tiers."""
        from x402_gateway.challenge import build_challenge
        challenge = build_challenge(
            resource="https://api.example.com/v1/chat",
            pricing_config=default_pricing_config,
            recipient="0x1234567890abcdef1234567890abcdef12345678",
        )
        tiers = challenge["extensions"]["cognitive_meter"]["meter_tiers"]
        assert isinstance(tiers, list)
        assert len(tiers) >= 1
        assert all(t in (0, 1) for t in tiers)

    def test_challenge_estimation_optional(self, default_pricing_config):
        """estimation field is optional; challenge without it must validate."""
        from x402_gateway.challenge import build_challenge
        challenge = build_challenge(
            resource="https://api.example.com/v1/chat",
            pricing_config=default_pricing_config,
            recipient="0x1234567890abcdef1234567890abcdef12345678",
        )
        # estimation may or may not be present; both are valid
        validate_against_schema(challenge, "challenge_402.schema.json")
