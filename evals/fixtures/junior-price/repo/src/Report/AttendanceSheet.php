<?php

declare(strict_types=1);

namespace Club\Report;

use Club\Course\Course;
use Club\Member\Member;

final class AttendanceSheet
{
    /** @param list<Member> $members */
    public function print(Course $course, array $members): string
    {
        $text = "{$course->name}, {$course->startsOn->format('d-m-Y')}\n";
        foreach ($members as $member) {
            $text .= "[ ] {$member->name}\n";
        }

        return $text;
    }
}
