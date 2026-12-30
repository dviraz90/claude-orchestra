<?php

declare(strict_types=1);

namespace Club\Course;

final class CoursePoster
{
    /** For the notice board; it shows the normal price. */
    public function print(Course $course): string
    {
        return sprintf(
            "%s\nStarts on %s\n%d.%02d euros\n",
            $course->name,
            $course->startsOn->format('d-m-Y'),
            intdiv($course->priceCents, 100),
            $course->priceCents % 100,
        );
    }
}
