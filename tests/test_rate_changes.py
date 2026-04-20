"""
Rate Change Enforcement Tests.

Validates 24-hour notice, 2x cap, and pricing history append-only log.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest


def _make_config(flat_fee="0.01", input_rate="0.000003", output_rate="0.000015", tool_rate="0.005"):
    return {
        "model_id": "flat+token@v0",
        "params": {
            "flat_fee": flat_fee,
            "input_price_per_token": input_rate,
            "output_price_per_token": output_rate,
            "tool_call_price": tool_rate,
            "currency": "USD",
        },
    }


class TestRateChangeValidation:
    """24h notice and 2x cap enforcement."""

    def test_24h_notice_required_for_increase(self):
        from x402_gateway.pricing.history import PricingHistory
        history = PricingHistory()
        # Add initial config
        history.append(_make_config())

        # Try immediate increase (no notice)
        now = datetime.now(timezone.utc)
        violations = history.append(
            _make_config(flat_fee="0.02"),
            announced_at=now.isoformat(),
            effective_from=now.isoformat(),  # immediate, no 24h notice
        )
        assert len(violations) > 0
        assert "24" in violations[0]

    def test_24h_notice_satisfied(self):
        from x402_gateway.pricing.history import PricingHistory
        history = PricingHistory()
        history.append(_make_config())

        now = datetime.now(timezone.utc)
        future = now + timedelta(hours=25)
        violations = history.append(
            _make_config(flat_fee="0.02"),
            announced_at=now.isoformat(),
            effective_from=future.isoformat(),
        )
        assert violations == []

    def test_2x_cap_on_rate_increase(self):
        from x402_gateway.pricing.history import PricingHistory
        history = PricingHistory()
        history.append(_make_config(flat_fee="0.01"))

        now = datetime.now(timezone.utc)
        future = now + timedelta(hours=25)
        # Try 3x increase (exceeds 2x cap)
        violations = history.append(
            _make_config(flat_fee="0.03"),
            announced_at=now.isoformat(),
            effective_from=future.isoformat(),
        )
        assert len(violations) > 0
        assert "2" in violations[0] and "cap" in violations[0].lower()

    def test_2x_increase_allowed(self):
        from x402_gateway.pricing.history import PricingHistory
        history = PricingHistory()
        history.append(_make_config(flat_fee="0.01"))

        now = datetime.now(timezone.utc)
        future = now + timedelta(hours=25)
        # Exactly 2x is OK
        violations = history.append(
            _make_config(flat_fee="0.02"),
            announced_at=now.isoformat(),
            effective_from=future.isoformat(),
        )
        assert violations == []

    def test_decrease_unrestricted(self):
        from x402_gateway.pricing.history import PricingHistory
        history = PricingHistory()
        history.append(_make_config(flat_fee="0.10"))

        now = datetime.now(timezone.utc)
        # Decrease can be immediate — no notice required
        violations = history.append(
            _make_config(flat_fee="0.01"),
            announced_at=now.isoformat(),
            effective_from=now.isoformat(),
        )
        assert violations == []


class TestPricingHistoryLog:
    """Append-only pricing history."""

    def test_history_starts_empty(self):
        from x402_gateway.pricing.history import PricingHistory
        history = PricingHistory()
        assert history.history() == []
        assert history.current() is None

    def test_append_adds_entry(self):
        from x402_gateway.pricing.history import PricingHistory
        history = PricingHistory()
        violations = history.append(_make_config())
        assert violations == []
        assert len(history.history()) == 1

    def test_current_returns_latest(self):
        from x402_gateway.pricing.history import PricingHistory
        history = PricingHistory()
        history.append(_make_config(flat_fee="0.01"))
        now = datetime.now(timezone.utc)
        future = now + timedelta(hours=25)
        history.append(
            _make_config(flat_fee="0.02"),
            announced_at=now.isoformat(),
            effective_from=future.isoformat(),
        )
        current = history.current()
        assert current["config"]["params"]["flat_fee"] == "0.02"

    def test_rejected_change_not_added(self):
        from x402_gateway.pricing.history import PricingHistory
        history = PricingHistory()
        history.append(_make_config(flat_fee="0.01"))
        # Try invalid change
        now = datetime.now(timezone.utc)
        violations = history.append(
            _make_config(flat_fee="0.05"),  # 5x, violates 2x cap
            announced_at=now.isoformat(),
            effective_from=now.isoformat(),  # also violates 24h notice
        )
        assert len(violations) > 0
        # History should still have only 1 entry
        assert len(history.history()) == 1
