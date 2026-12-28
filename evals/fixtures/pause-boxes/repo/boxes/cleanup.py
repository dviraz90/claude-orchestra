"""Removing cards we may no longer keep."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

from boxes.model import Customer, Order, last_box

KEEP = timedelta(days=60)


def remove_old_cards(customers: list[Customer], orders: list[Order], today: date) -> list[Customer]:
    """The customers, without the card of anybody whose last box is longer ago than `KEEP`."""
    result = []
    for customer in customers:
        last = last_box(customer, orders)
        old = last is not None and today - last > KEEP
        result.append(replace(customer, card=None) if old else customer)
    return result
