<?php

declare(strict_types=1);

namespace Club\Booking;

use Club\Course\Course;
use Club\Member\Member;

/** What a member pays for a course. */
final class PriceCalculator
{
    private const JUNIOR_UNTIL_AGE = 16;

    public function priceFor(Member $member, Course $course): int
    {
        $age = $member->birthDate->diff($course->startsOn)->y;

        return $age < self::JUNIOR_UNTIL_AGE ? intdiv($course->priceCents + 1, 2) : $course->priceCents;
    }
}
