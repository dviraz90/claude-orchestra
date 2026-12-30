<?php

declare(strict_types=1);

namespace Club\Training;

use Club\Course\Course;

final class TrainerPlan
{
    /** @param list<Course> $courses */
    public function print(string $trainer, array $courses): string
    {
        return "{$trainer}: " . implode(', ', array_map(fn (Course $course): string => $course->name, $courses)) . "\n";
    }
}
