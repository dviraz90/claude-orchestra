"""The label on a box."""
from __future__ import annotations

from boxes.model import Customer, Order


def label(order: Order, customer: Customer) -> str:
    return f"{customer.name}\n{customer.address}\n{order.size} · week of {order.week:%d-%m-%Y}"
