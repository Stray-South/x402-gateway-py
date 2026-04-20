"""
Consumer Protection Engine.

Implements spending caps, price ceilings, and anomaly detection
to protect consumers from unexpected charges.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import List, Optional, Tuple

# $10 max per request for exact scheme (consumer protection)
EXACT_SCHEME_PRICE_CEILING = Decimal("10.00000000")


def _to_decimal(value: str, name: str = "value") -> Decimal:
    """Safe Decimal conversion with NaN/Infinity rejection."""
    try:
        d = Decimal(value)
    except (InvalidOperation, TypeError, ValueError) as e:
        raise ValueError(f"Invalid {name}: {value!r} — {e}")
    if not d.is_finite():
        raise ValueError(f"Invalid {name}: {value!r} — must be finite")
    return d


def check_price_ceiling(
    amount: str,
    scheme: str = "exact",
    ceiling: Optional[str] = None,
) -> Tuple[bool, Optional[str]]:
    """Check if amount is within the price ceiling for the scheme.

    Returns:
        (ok, message) — ok is True if within ceiling, False if exceeded.
    """
    if scheme != "exact":
        return True, None

    limit = _to_decimal(ceiling, "ceiling") if ceiling else EXACT_SCHEME_PRICE_CEILING
    price = _to_decimal(amount, "amount")

    if price > limit:
        return False, f"Price ${amount} exceeds ${format(limit, 'f')} ceiling for exact scheme"

    return True, None


def check_spending_cap(
    amount: str,
    session_total: str,
    cap: str,
) -> Tuple[bool, Optional[str]]:
    """Check if adding amount would exceed the session spending cap.

    Returns:
        (ok, warning_or_none) — ok is True if within cap.
        If the total after this request would be within 80-100% of cap,
        returns a low-balance warning message.
    """
    price = _to_decimal(amount, "amount")
    total = _to_decimal(session_total, "session_total")
    limit = _to_decimal(cap, "cap")

    new_total = total + price

    if new_total > limit:
        return False, f"Spending cap exceeded: ${format(new_total, 'f')} > ${cap}"

    # Low-balance warning at 80%
    threshold = limit * Decimal("0.80")
    if new_total >= threshold:
        remaining = limit - new_total
        return True, f"Low balance warning: ${format(remaining, 'f')} remaining of ${cap} cap"

    return True, None


def detect_anomaly(
    amount: str,
    recent_amounts: List[str],
    threshold_multiplier: str = "5.0",
) -> Tuple[bool, Optional[str]]:
    """Detect anomalous pricing (amount >> recent median).

    Returns:
        (is_anomaly, message) — is_anomaly is True if the amount
        exceeds threshold_multiplier * median of recent amounts.
    """
    if not recent_amounts:
        return False, None

    prices = sorted(_to_decimal(a, "recent_amount") for a in recent_amounts)
    n = len(prices)

    # Median
    if n % 2 == 1:
        median = prices[n // 2]
    else:
        median = (prices[n // 2 - 1] + prices[n // 2]) / 2

    if median == 0:
        return False, None

    multiplier = _to_decimal(threshold_multiplier, "threshold_multiplier")
    price = _to_decimal(amount, "amount")
    threshold = median * multiplier

    if price > threshold:
        return True, (
            f"Anomaly: ${amount} is {format(price / median, '.1f')}x "
            f"the median (${format(median, 'f')})"
        )

    return False, None
