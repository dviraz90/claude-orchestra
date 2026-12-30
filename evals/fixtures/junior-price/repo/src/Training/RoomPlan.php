<?php

declare(strict_types=1);

namespace Club\Training;

use Club\Course\Course;

final class RoomPlan
{
    /** @var array<string, string> */
    private array $rooms = [];

    public function book(Course $course, string $room): void
    {
        $this->rooms[$course->name] = $room;
    }

    public function roomFor(Course $course): string
    {
        return $this->rooms[$course->name] ?? 'Main hall';
    }
}
