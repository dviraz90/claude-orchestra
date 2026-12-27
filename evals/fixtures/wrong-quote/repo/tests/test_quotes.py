from __future__ import annotations

import unittest

from shipping.quotes import QuoteService


class QuoteTest(unittest.TestCase):
    def test_quote_per_country(self) -> None:
        service = QuoteService()
        self.assertEqual(service.quote_cents("DE", 1900), 990)
        self.assertEqual(service.quote_cents("AT", 1900), 1190)

    def test_insurance(self) -> None:
        self.assertEqual(QuoteService().quote_cents("DE", 400, insured=True), 640)

    def test_the_same_parcel_is_looked_up_once(self) -> None:
        calls: list[int] = []

        def lookup(country: str, weight_g: int) -> int:
            calls.append(weight_g)
            return 990

        service = QuoteService(lookup)
        self.assertEqual([service.quote_cents("DE", 1900) for _ in range(3)], [990] * 3)
        self.assertEqual(calls, [1900])
