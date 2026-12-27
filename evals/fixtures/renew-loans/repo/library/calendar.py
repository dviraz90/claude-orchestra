"""When the library is open, and the due dates that follow from it."""
from __future__ import annotations

from datetime import date, timedelta

LOAN_DAYS = 14
CLOSED_WEEKDAYS = {4, 5}  # Friday and Saturday


def next_open_day(day: date) -> date:
    """`day` itself, or the first open day after it."""
    while day.weekday() in CLOSED_WEEKDAYS:
        day += timedelta(days=1)
    return day


def due_date(start: date) -> date:
    """The due date of a loan period that starts on `start`."""
    return next_open_day(start + timedelta(days=LOAN_DAYS))
