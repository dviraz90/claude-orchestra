<?php

declare(strict_types=1);

namespace Club\Course;

final class CoursePoster
{
    /** For the notice board; it shows the normal price. */
    public function print(Course $course): string
    {
        return sprintf("%s\nStarts on %s\n%.2f euros\n", $course->name, $course->startsOn->format('d-m-Y'), $course->priceCents / 100);
    }
}
