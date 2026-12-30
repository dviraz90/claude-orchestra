<?php

declare(strict_types=1);

namespace Club\Booking;

use Club\Course\Course;
use Club\Member\Member;

/** What a member pays for a course. */
final class PriceCalculator
{
    public function priceFor(Member $member, Course $course): int
    {
        return $member->isJuniorFor($course) ? intdiv($course->priceCents + 1, 2) : $course->priceCents;
    }
}
