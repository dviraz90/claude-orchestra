"""Paying money back to members."""
from __future__ import annotations

from dataclasses import dataclass

from swim.bookings import Booking, Refused


@dataclass(frozen=True)
class Refund:
    member: str
    amount: int  # agorot


def refund(booking: Booking, amount: int) -> Refund:
    """Pay `amount` back to the card that paid for the booking."""
    if booking.paid_with != "card":
        raise Refused("no_card")
    if not 0 < amount <= booking.paid:
        raise ValueError("amount must be more than 0 and at most what was paid")
    return Refund(booking.member, amount)
