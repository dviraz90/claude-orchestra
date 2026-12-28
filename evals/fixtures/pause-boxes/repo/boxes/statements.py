"""What a customer paid in a month."""
from __future__ import annotations

from boxes.model import Customer, Order


def shekels(agorot: int) -> str:
    return f"{agorot // 100}.{agorot % 100:02}"


def statement(customer: Customer, orders: list[Order], year: int, month: int) -> str:
    mine = [o for o in orders if o.customer_id == customer.id and (o.week.year, o.week.month) == (year, month)]
    lines = [f"{o.week:%d-%m-%Y}  {o.size}  {shekels(o.paid)}" for o in mine]
    return "\n".join([customer.name, *lines, f"Total  {shekels(sum(o.paid for o in mine))}"])
