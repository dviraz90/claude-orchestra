from __future__ import annotations

import unittest
from datetime import date

from swim.bookings import Booking, Course, Refused, book
from swim.payments import Refund, refund

COURSE = Course("Beginners", (date(2026, 3, 1), date(2026, 3, 8), date(2026, 3, 15)), places=2, price=36000)


class BookTest(unittest.TestCase):
    def refused(self, taken: list[Booking], today: date) -> str:
        with self.assertRaises(Refused) as refused:
            book("m3", COURSE, taken, "card", today)
        return refused.exception.reason

    def test_new_booking(self) -> None:
        self.assertEqual(book("m1", COURSE, [], "card", date(2026, 2, 28)), Booking("m1", COURSE, 36000, "card"))

    def test_refused_when_the_course_has_started(self) -> None:
        self.assertEqual(self.refused([], date(2026, 3, 1)), "started")

    def test_refused_when_the_course_is_full(self) -> None:
        taken = [Booking(m, COURSE, 36000, "card") for m in ("m1", "m2")]
        self.assertEqual(self.refused(taken, date(2026, 2, 1)), "full")


class RefundTest(unittest.TestCase):
    def test_back_to_the_card(self) -> None:
        self.assertEqual(refund(Booking("m1", COURSE, 36000, "card"), 12000), Refund("m1", 12000))

    def test_a_voucher_is_not_paid_out(self) -> None:
        with self.assertRaises(Refused) as refused:
            refund(Booking("m1", COURSE, 36000, "voucher"), 36000)
        self.assertEqual(refused.exception.reason, "no_card")
