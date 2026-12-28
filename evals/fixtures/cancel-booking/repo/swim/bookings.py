"""Booking a course of swimming lessons."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


class Refused(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Course:
    name: str
    lessons: tuple[date, ...]
    places: int
    price: int  # agorot, for all lessons together


@dataclass(frozen=True)
class Booking:
    member: str
    course: Course
    paid: int  # agorot
    paid_with: str  # "card" or "voucher"


def book(member: str, course: Course, taken: list[Booking], paid_with: str, today: date) -> Booking:
    """A new booking, unless the course has started or is full. `taken` holds the bookings of the course."""
    if today >= course.lessons[0]:
        raise Refused("started")
    if len(taken) >= course.places:
        raise Refused("full")
    return Booking(member, course, course.price, paid_with)
