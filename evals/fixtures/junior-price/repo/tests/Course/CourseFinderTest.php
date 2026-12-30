<?php

declare(strict_types=1);

namespace Club\Tests\Course;

use Club\Course\Course;
use Club\Course\CourseFinder;
use PHPUnit\Framework\TestCase;

final class CourseFinderTest extends TestCase
{
    public function testFindsByName(): void
    {
        $judo = new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05'));

        self::assertSame([$judo], (new CourseFinder())->find([$judo, new Course('Chess', 2000, new \DateTimeImmutable('2026-03-02'))], 'jud'));
    }
}
