from __future__ import annotations

import unittest
from datetime import date

from library.loans import MAX_LOANS, Loan, LoanRefused, lend

TODAY = date(2026, 1, 4)


class LendTest(unittest.TestCase):
    def test_new_loan(self) -> None:
        self.assertEqual(lend("m1", "b1", [], TODAY), Loan("m1", "b1", date(2026, 1, 18)))

    def test_refused_with_an_overdue_book(self) -> None:
        with self.assertRaises(LoanRefused) as refused:
            lend("m1", "b2", [Loan("m1", "b1", date(2026, 1, 1))], TODAY)
        self.assertEqual(refused.exception.reason, "overdue")

    def test_refused_with_too_many_loans(self) -> None:
        loans = [Loan("m1", f"b{n}", date(2026, 1, 11)) for n in range(MAX_LOANS)]
        with self.assertRaises(LoanRefused) as refused:
            lend("m1", "b9", loans, TODAY)
        self.assertEqual(refused.exception.reason, "too_many")
