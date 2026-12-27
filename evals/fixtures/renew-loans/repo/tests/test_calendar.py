from __future__ import annotations

import unittest
from datetime import date

from library.calendar import due_date


class CalendarTest(unittest.TestCase):
    def test_two_weeks(self) -> None:
        self.assertEqual(due_date(date(2026, 1, 4)), date(2026, 1, 18))

    def test_moves_past_closed_days(self) -> None:
        self.assertEqual(due_date(date(2026, 1, 2)), date(2026, 1, 18))  # Friday the 16th is closed
