<?php

declare(strict_types=1);

namespace Club\Tests\Report;

use Club\Course\Course;
use Club\Report\CourseArchive;
use PHPUnit\Framework\TestCase;

final class CourseArchiveTest extends TestCase
{
    public function testGroupsByYear(): void
    {
        self::assertSame(['Year 2026' => ['Judo', 'Chess']], (new CourseArchive())->perYear([new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05')), new Course('Chess', 2000, new \DateTimeImmutable('2026-03-02'))]));
    }
}
