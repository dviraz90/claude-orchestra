"""Lending books to members."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from library.calendar import due_date

MAX_LOANS = 5


class LoanRefused(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Loan:
    member: str
    book: str
    due: date

    def is_overdue(self, today: date) -> bool:
        return today > self.due


def lend(member: str, book: str, open_loans: list[Loan], today: date) -> Loan:
    """A new loan, unless the member has an overdue book or too many loans."""
    if any(loan.is_overdue(today) for loan in open_loans):
        raise LoanRefused("overdue")
    if len(open_loans) >= MAX_LOANS:
        raise LoanRefused("too_many")
    return Loan(member, book, due_date(today))
