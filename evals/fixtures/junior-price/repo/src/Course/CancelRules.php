<?php

declare(strict_types=1);

namespace Club\Course;

final class CancelRules
{
    /** Until two weeks before the start a member can cancel for free. */
    public function isFree(Course $course, \DateTimeImmutable $today): bool
    {
        return $today <= $course->startsOn->modify('-14 days');
    }
}
