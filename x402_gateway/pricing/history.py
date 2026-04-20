"""
Pricing History and Rate Change Enforcement.

Append-only pricing history log with validation:
- 24-hour notice required for rate increases
- 2x cap per rate parameter increase
- Decreases are unrestricted (consumer-friendly)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional


NOTICE_HOURS = 24
MAX_INCREASE_MULTIPLIER = Decimal("2")

RATE_PARAMS = [
    "flat_fee",
    "input_price_per_token",
    "output_price_per_token",
    "tool_call_price",
]


class PricingHistory:
    """Append-only pricing history log with rate change validation."""

    def __init__(self, entries: Optional[List[Dict[str, Any]]] = None):
        self._entries: List[Dict[str, Any]] = list(entries or [])

    def current(self) -> Optional[Dict[str, Any]]:
        """Return the currently active pricing config entry."""
        if not self._entries:
            return None
        return self._entries[-1]

    def history(self) -> List[Dict[str, Any]]:
        """Return full history for well-known endpoint."""
        return list(self._entries)

    def append(
        self,
        config: Dict[str, Any],
        *,
        announced_at: Optional[str] = None,
        effective_from: Optional[str] = None,
    ) -> List[str]:
        """Add a new pricing config to history.

        Validates 24h notice + 2x cap for increases.

        Args:
            config: The new pricing config dict (must have "params").
            announced_at: ISO timestamp when the change was announced.
            effective_from: ISO timestamp when the change takes effect.

        Returns:
            List of violations (empty = ok, change accepted).
        """
        now = datetime.now(timezone.utc)

        if announced_at is None:
            announced_at = now.isoformat()
        if effective_from is None:
            effective_from = (now + timedelta(hours=NOTICE_HOURS)).isoformat()

        violations = []

        if self._entries:
            old_params = self._entries[-1].get("config", {}).get("params", {})
            new_params = config.get("params", {})
            violations = validate_rate_change(old_params, new_params, announced_at, effective_from)

        if not violations:
            self._entries.append({
                "config": config,
                "announced_at": announced_at,
                "effective_from": effective_from,
            })

        return violations


def validate_rate_change(
    old_params: Dict[str, Any],
    new_params: Dict[str, Any],
    announced_at: str,
    effective_from: str,
) -> List[str]:
    """Validate a rate change against consumer protection rules.

    Returns list of violation messages (empty = change is valid).
    """
    violations = []

    # Check 24-hour notice for increases
    try:
        announced = datetime.fromisoformat(announced_at)
        effective = datetime.fromisoformat(effective_from)
        notice_delta = effective - announced

        has_increase = False
        for param in RATE_PARAMS:
            old_val = Decimal(str(old_params.get(param, "0")))
            new_val = Decimal(str(new_params.get(param, "0")))
            if new_val > old_val:
                has_increase = True
                break

        if has_increase and notice_delta < timedelta(hours=NOTICE_HOURS):
            violations.append(
                f"Rate increase requires {NOTICE_HOURS}h notice. "
                f"Got {notice_delta.total_seconds() / 3600:.1f}h."
            )
    except (ValueError, TypeError) as e:
        violations.append(f"Invalid timestamp: {e}")

    # Check 2x cap per parameter
    for param in RATE_PARAMS:
        old_val = Decimal(str(old_params.get(param, "0")))
        new_val = Decimal(str(new_params.get(param, "0")))

        if new_val > old_val and old_val > 0:
            ratio = new_val / old_val
            if ratio > MAX_INCREASE_MULTIPLIER:
                violations.append(
                    f"{param}: increase from {old_val} to {new_val} "
                    f"({ratio:.1f}x) exceeds {MAX_INCREASE_MULTIPLIER}x cap."
                )

    return violations
