from __future__ import annotations

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from boxes.cleanup import remove_old_cards
from boxes.forecast import kilos
from boxes.labels import label
from boxes.model import Customer, Order, Subscription
from boxes.orders import NoCard, make_orders
from boxes.rounds import rounds
from boxes.statements import statement
from boxes.winback import winback_mails

START = date(2025, 3, 3)
NOA = Customer(1, "Noa", "noa@example.com", "Elm Street 4", "north", "tok_1")
BOX = Subscription(1, 1, "small", START)


def week(n: int) -> date:
    return START + timedelta(weeks=n)


class Boxes(unittest.TestCase):
    def orders(self, *weeks: int, customer: Customer = NOA) -> list[Order]:
        self.charged: list[tuple[str, int]] = []
        return [o for n in weeks for o in make_orders(week(n), [BOX], {1: customer},
                                                      lambda card, amount: self.charged.append((card, amount)))]

    def test_the_tenth_box_is_free_and_the_others_keep_the_first_price(self) -> None:
        paid = [o.paid for o in self.orders(*range(11))]
        self.assertEqual(paid, [7900] * 9 + [0, 7900])
        self.assertEqual(len(self.charged), 10)

    def test_no_box_outside_the_subscription(self) -> None:
        self.assertEqual(self.orders(-1), [])
        ended = Subscription(1, 1, "small", START, week(2))
        self.assertEqual([kilos(week(n), [ended]) for n in range(3)], [4, 4, 0])

    def test_no_card(self) -> None:
        with self.assertRaises(NoCard):
            self.orders(0, customer=remove_old_cards([NOA], self.orders(0), week(9))[0])

    def test_a_card_is_kept_for_sixty_days(self) -> None:
        orders = self.orders(0)
        self.assertEqual(remove_old_cards([NOA], orders, START + timedelta(days=60)), [NOA])
        self.assertIsNone(remove_old_cards([NOA], orders, START + timedelta(days=61))[0].card)

    def test_one_mail_after_three_weeks(self) -> None:
        orders = self.orders(0, 1)
        self.assertEqual([len(winback_mails([NOA], orders, week(n))) for n in range(6)], [0, 0, 0, 0, 1, 0])

    def test_papers(self) -> None:
        orders = self.orders(0)
        self.assertEqual(rounds(START, orders, {1: NOA}), {"north": ["Elm Street 4"]})
        self.assertIn("week of 03-03-2025", label(orders[0], NOA))
        self.assertTrue(statement(NOA, orders, 2025, 3).endswith("Total  79.00"))


if __name__ == "__main__":
    unittest.main()
