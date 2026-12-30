<?php

declare(strict_types=1);

namespace Club\Tests\Message;

use Club\Course\Course;
use Club\Member\Member;
use Club\Message\CourseReminder;
use PHPUnit\Framework\TestCase;

final class CourseReminderTest extends TestCase
{
    public function testNamesTheDay(): void
    {
        self::assertSame("Hello Ana, Judo starts on 05-10-2026.\n", (new CourseReminder())->print(new Member('Ana', new \DateTimeImmutable('1985-03-12')), new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05'))));
    }
}
