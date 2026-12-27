"""The weight of an order as it is shipped."""
from __future__ import annotations

from collections.abc import Iterable

PACKAGING_G = 120


def parcel_weight_g(items: Iterable[tuple[int, int]]) -> int:
    """Weight of (item weight in grams, quantity) pairs, with the packaging."""
    total = sum(weight_g * quantity for weight_g, quantity in items)
    if total <= 0:
        raise ValueError("A parcel needs at least one item.")
    return total + PACKAGING_G
