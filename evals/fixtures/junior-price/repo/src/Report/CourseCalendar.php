<?php

declare(strict_types=1);

namespace Club\Report;

use Club\Course\Course;

final class CourseCalendar
{
    /** @param list<Course> $courses */
    public function print(array $courses): string
    {
        usort($courses, fn (Course $a, Course $b): int => $a->startsOn <=> $b->startsOn);

        return implode('', array_map(fn (Course $course): string => "{$course->startsOn->format('d-m-Y')} {$course->name}\n", $courses));
    }
}
