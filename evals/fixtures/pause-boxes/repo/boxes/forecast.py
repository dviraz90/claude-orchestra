"""How much the farms should bring."""
from __future__ import annotations

from datetime import date

from boxes.model import Subscription

KILOS = {"small": 4, "family": 8}


def kilos(week: date, subscriptions: list[Subscription]) -> int:
    return sum(KILOS[s.size] for s in subscriptions if s.runs_in(week))
