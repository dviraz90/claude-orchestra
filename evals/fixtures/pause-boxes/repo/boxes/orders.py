"""Making and charging the orders of a week."""
from __future__ import annotations

from datetime import date
from typing import Callable

from boxes.model import Customer, Order, Subscription
from boxes.pricing import price
from boxes.rewards import is_free


class NoCard(Exception):
    """There is no card to charge."""


def make_orders(week: date, subscriptions: list[Subscription], customers: dict[int, Customer],
                charge: Callable[[str, int], None]) -> list[Order]:
    """One order for each subscription that runs in `week`, charged unless the box is free."""
    orders = []
    for s in subscriptions:
        if not s.runs_in(week):
            continue
        amount = 0 if is_free(s, week) else price(s)
        if amount:
            card = customers[s.customer_id].card
            if card is None:
                raise NoCard(s.customer_id)
            charge(card, amount)
        orders.append(Order(s.id, s.customer_id, week, s.size, amount))
    return orders
