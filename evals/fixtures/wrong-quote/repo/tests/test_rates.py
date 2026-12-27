from __future__ import annotations

import unittest

from shipping.rates import rate_cents


class RateTest(unittest.TestCase):
    def test_a_band_includes_its_limit(self) -> None:
        self.assertEqual(rate_cents("DE", 500), 390)
        self.assertEqual(rate_cents("DE", 501), 690)
        self.assertEqual(rate_cents("AT", 2000), 1190)

    def test_too_heavy(self) -> None:
        with self.assertRaises(ValueError):
            rate_cents("DE", 5001)
