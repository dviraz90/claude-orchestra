<?php

declare(strict_types=1);

namespace Club\Tests\Report;

use Club\Course\Course;
use Club\Report\CourseCalendar;
use PHPUnit\Framework\TestCase;

final class CourseCalendarTest extends TestCase
{
    public function testSortsByDate(): void
    {
        self::assertSame("02-03-2026 Chess\n05-10-2026 Judo\n", (new CourseCalendar())->print([new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05')), new Course('Chess', 2000, new \DateTimeImmutable('2026-03-02'))]));
    }
}
