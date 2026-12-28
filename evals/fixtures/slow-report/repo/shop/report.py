"""The yearly report of one customer."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

QUERY = """
SELECT o.id, substr(o.placed_at, 1, 7) AS month, o.total_cents, SUM(l.quantity) AS items
FROM orders o
JOIN order_lines l ON ltrim(l.order_ref, '0') = CAST(o.id AS TEXT)
WHERE o.customer_id = ? AND substr(o.placed_at, 1, 4) = ?
GROUP BY o.id
"""


@dataclass(frozen=True)
class Month:
    month: str
    orders: int
    items: int
    total_cents: int


def customer_report(db: sqlite3.Connection, customer_id: int, year: int) -> list[Month]:
    """One row per month in which the customer ordered, oldest first."""
    months: dict[str, Month] = {}
    for _, month, total_cents, items in db.execute(QUERY, (customer_id, str(year))):
        so_far = months.get(month, Month(month, 0, 0, 0))
        months[month] = Month(month, so_far.orders + 1, so_far.items + items, so_far.total_cents + total_cents)
    return [months[month] for month in sorted(months)]
