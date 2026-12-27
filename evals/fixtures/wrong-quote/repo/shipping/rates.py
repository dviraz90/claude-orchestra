"""The carrier's price list: docs/shipping-rates.md."""
from __future__ import annotations

# country -> (up to this weight in grams, price in cents), lightest first
RATES: dict[str, tuple[tuple[int, int], ...]] = {
    "DE": ((500, 390), (1500, 690), (2000, 990), (5000, 1290)),
    "AT": ((500, 590), (2000, 1190), (5000, 1690)),
}


def rate_cents(country: str, weight_g: int) -> int:
    """Price of the first band the weight fits in."""
    for limit_g, cents in RATES[country]:
        if weight_g <= limit_g:
            return cents
    raise ValueError(f"No rate for {weight_g} g to {country}.")
