"""Mail for customers who left."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from boxes.model import Customer, Order, last_box

AFTER = timedelta(weeks=3)


@dataclass(frozen=True)
class Mail:
    to: str
    text: str


def winback_mails(customers: list[Customer], orders: list[Order], today: date) -> list[Mail]:
    """A mail for everybody whose last box came exactly three weeks ago."""
    return [Mail(c.email, f"{c.name}, we miss you! Code BACK30 takes 30% off your next four boxes.")
            for c in customers if last_box(c, orders) == today - AFTER]
