<?php

declare(strict_types=1);

namespace Club\Message;

use Club\Course\Course;
use Club\Member\Member;

final class CourseReminder
{
    public function print(Member $member, Course $course): string
    {
        return "Hello {$member->name}, {$course->name} starts on {$course->startsOn->format('d-m-Y')}.\n";
    }
}
