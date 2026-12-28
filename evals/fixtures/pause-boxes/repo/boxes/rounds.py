"""The addresses each driver visits."""
from __future__ import annotations

from datetime import date

from boxes.model import Customer, Order


def rounds(week: date, orders: list[Order], customers: dict[int, Customer]) -> dict[str, list[str]]:
    """The addresses with a box in `week`, by area."""
    result: dict[str, list[str]] = {}
    for order in orders:
        if order.week == week:
            customer = customers[order.customer_id]
            result.setdefault(customer.area, []).append(customer.address)
    return {area: sorted(addresses) for area, addresses in sorted(result.items())}
