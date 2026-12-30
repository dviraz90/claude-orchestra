<?php

declare(strict_types=1);

namespace Club\Course;

use Club\Member\Member;

final class WaitingList
{
    /** @var array<string, list<Member>> */
    private array $waiting = [];

    public function add(Course $course, Member $member): void
    {
        $this->waiting[$course->name][] = $member;
    }

    public function next(Course $course): ?Member
    {
        return $this->waiting[$course->name][0] ?? null;
    }
}
