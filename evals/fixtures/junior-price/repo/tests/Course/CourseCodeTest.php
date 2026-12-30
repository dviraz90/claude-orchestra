<?php

declare(strict_types=1);

namespace Club\Tests\Course;

use Club\Course\Course;
use Club\Course\CourseCode;
use PHPUnit\Framework\TestCase;

final class CourseCodeTest extends TestCase
{
    public function testHasNameAndMonth(): void
    {
        self::assertSame('JUD-2610', (new CourseCode())->of(new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05'))));
    }
}
