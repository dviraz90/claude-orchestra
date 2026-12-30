<?php

declare(strict_types=1);

namespace Club\Report;

use Club\Course\Course;

final class CourseArchive
{
    /**
     * @param list<Course> $courses
     * @return array<string, list<string>> the names per year
     */
    public function perYear(array $courses): array
    {
        $years = [];
        foreach ($courses as $course) {
            $years['Year ' . $course->startsOn->format('Y')][] = $course->name;
        }

        return $years;
    }
}
