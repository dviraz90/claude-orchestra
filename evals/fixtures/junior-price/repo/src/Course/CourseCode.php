<?php

declare(strict_types=1);

namespace Club\Course;

final class CourseCode
{
    /** Short name for the calendar, such as JUD-2610. */
    public function of(Course $course): string
    {
        return strtoupper(substr($course->name, 0, 3)) . '-' . $course->startsOn->format('ym');
    }
}
