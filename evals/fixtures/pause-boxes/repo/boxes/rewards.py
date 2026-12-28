"""The free box."""
from __future__ import annotations

from datetime import date

from boxes.model import Subscription

EVERY = 10


def is_free(subscription: Subscription, week: date) -> bool:
    """Whether the box of this week is free."""
    number = (week - subscription.started).days // 7 + 1
    return number % EVERY == 0
