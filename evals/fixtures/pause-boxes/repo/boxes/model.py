"""Customers, their subscriptions, and the orders made for them."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Customer:
    id: int
    name: str
    email: str
    address: str
    area: str
    card: str | None  # the payment company's token, never the number


@dataclass(frozen=True)
class Subscription:
    id: int
    customer_id: int
    size: str  # a key of pricing.PRICES
    started: date  # a Monday
    ended: date | None = None  # the first Monday without a box

    def runs_in(self, week: date) -> bool:
        return self.started <= week and (self.ended is None or week < self.ended)


@dataclass(frozen=True)
class Order:
    subscription_id: int
    customer_id: int
    week: date
    size: str
    paid: int  # agorot


def last_box(customer: Customer, orders: list[Order]) -> date | None:
    """The week of the customer's latest box, or None before the first."""
    return max((o.week for o in orders if o.customer_id == customer.id), default=None)
