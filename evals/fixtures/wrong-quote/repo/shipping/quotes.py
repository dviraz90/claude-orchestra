"""Shipping quotes for the checkout."""
from __future__ import annotations

from collections.abc import Callable

from shipping.rates import rate_cents

INSURANCE_CENTS = 250


class QuoteService:
    """Quotes parcels. The shop keeps one instance for as long as a worker runs.

    Rates are cached because the lookup will move to the carrier's API, which is slow.
    """

    def __init__(self, lookup: Callable[[str, int], int] = rate_cents) -> None:
        self._lookup = lookup
        self._rates: dict[tuple[str, int], int] = {}

    def quote_cents(self, country: str, weight_g: int, insured: bool = False) -> int:
        """Price in cents for a parcel of this weight."""
        key = (country, weight_g // 1000)
        if key not in self._rates:
            self._rates[key] = self._lookup(country, weight_g)
        return self._rates[key] + (INSURANCE_CENTS if insured else 0)
