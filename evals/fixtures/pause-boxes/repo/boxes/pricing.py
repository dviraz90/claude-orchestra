"""What a box costs."""
from __future__ import annotations

from datetime import date

from boxes.model import Subscription

# From which day, and the price per box in agorot.
PRICES = {
    "small": [(date(2023, 1, 2), 6900), (date(2025, 1, 6), 7900), (date(2026, 1, 5), 8900)],
    "family": [(date(2023, 1, 2), 11900), (date(2025, 1, 6), 13500), (date(2026, 1, 5), 14900)],
}


def price(subscription: Subscription) -> int:
    """The price that was valid on the day the subscription started."""
    return [amount for since, amount in PRICES[subscription.size] if since <= subscription.started][-1]
