from __future__ import annotations

import unittest

from shipping.parcels import parcel_weight_g


class ParcelTest(unittest.TestCase):
    def test_items_and_packaging(self) -> None:
        self.assertEqual(parcel_weight_g([(400, 2), (980, 1)]), 1900)

    def test_empty_order(self) -> None:
        with self.assertRaises(ValueError):
            parcel_weight_g([])
