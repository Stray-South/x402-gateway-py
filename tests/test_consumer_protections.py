"""
Consumer Protection Tests.

Validates price ceiling, spending caps, and anomaly detection.
"""

from __future__ import annotations

import pytest


class TestPriceCeiling:
    """$10 ceiling for exact scheme."""

    def test_within_ceiling_passes(self):
        from x402_gateway.protections import check_price_ceiling
        ok, msg = check_price_ceiling("5.00000000", scheme="exact")
        assert ok is True
        assert msg is None

    def test_exceeds_ceiling_fails(self):
        from x402_gateway.protections import check_price_ceiling
        ok, msg = check_price_ceiling("15.00000000", scheme="exact")
        assert ok is False
        assert "ceiling" in msg

    def test_exact_at_ceiling_passes(self):
        from x402_gateway.protections import check_price_ceiling
        ok, msg = check_price_ceiling("10.00000000", scheme="exact")
        assert ok is True

    def test_non_exact_scheme_no_ceiling(self):
        from x402_gateway.protections import check_price_ceiling
        ok, msg = check_price_ceiling("999.00000000", scheme="upto")
        assert ok is True

    def test_custom_ceiling(self):
        from x402_gateway.protections import check_price_ceiling
        ok, msg = check_price_ceiling("3.00000000", scheme="exact", ceiling="2.00000000")
        assert ok is False


class TestSpendingCap:
    """Session spending cap enforcement."""

    def test_within_cap(self):
        from x402_gateway.protections import check_spending_cap
        ok, msg = check_spending_cap("1.00", session_total="5.00", cap="100.00")
        assert ok is True
        assert msg is None

    def test_exceeds_cap(self):
        from x402_gateway.protections import check_spending_cap
        ok, msg = check_spending_cap("10.00", session_total="95.00", cap="100.00")
        assert ok is False
        assert "exceeded" in msg

    def test_low_balance_warning(self):
        from x402_gateway.protections import check_spending_cap
        ok, msg = check_spending_cap("1.00", session_total="85.00", cap="100.00")
        assert ok is True
        assert msg is not None
        assert "Low balance" in msg


class TestAnomalyDetection:
    """Anomaly detection for outlier prices."""

    def test_normal_price_not_anomaly(self):
        from x402_gateway.protections import detect_anomaly
        recent = ["0.01000000", "0.01200000", "0.00800000", "0.01100000"]
        is_anomaly, msg = detect_anomaly("0.01500000", recent)
        assert is_anomaly is False

    def test_outlier_detected(self):
        from x402_gateway.protections import detect_anomaly
        recent = ["0.01000000", "0.01200000", "0.00800000", "0.01100000"]
        is_anomaly, msg = detect_anomaly("1.00000000", recent)
        assert is_anomaly is True
        assert "Anomaly" in msg

    def test_empty_history_no_anomaly(self):
        from x402_gateway.protections import detect_anomaly
        is_anomaly, msg = detect_anomaly("100.00000000", [])
        assert is_anomaly is False
