<?php

declare(strict_types=1);

namespace Club\Member;

use Club\Course\Course;

final class Member
{
    private const LAST_JUNIOR_AGE = 17;

    public function __construct(
        public readonly string $name,
        public readonly \DateTimeImmutable $birthDate,
    ) {
    }

    /** The age on 1 September counts for every course of the season, until 31 August. */
    public function isJuniorFor(Course $course): bool
    {
        $year = (int) $course->startsOn->format('Y') - ((int) $course->startsOn->format('n') < 9 ? 1 : 0);

        return $this->birthDate->diff($course->startsOn->setDate($year, 9, 1))->y <= self::LAST_JUNIOR_AGE;
    }
}
