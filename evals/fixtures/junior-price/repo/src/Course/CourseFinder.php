<?php

declare(strict_types=1);

namespace Club\Course;

final class CourseFinder
{
    /**
     * @param list<Course> $courses
     * @return list<Course>
     */
    public function find(array $courses, string $words): array
    {
        return array_values(array_filter($courses, fn (Course $course): bool => stripos($course->name, $words) !== false));
    }
}
