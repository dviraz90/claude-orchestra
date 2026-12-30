<?php

declare(strict_types=1);

namespace Club\Tests\Report;

use Club\Course\Course;
use Club\Member\Member;
use Club\Report\MonthlyStatement;
use PHPUnit\Framework\TestCase;

final class MonthlyStatementTest extends TestCase
{
    public function testListsTheCoursesAndTheTotal(): void
    {
        $courses = [
            new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05')),
            new Course('Climbing', 6000, new \DateTimeImmutable('2026-10-12')),
        ];
        $statement = new MonthlyStatement();

        self::assertSame(
            "Statement for Ana\nJudo: 45.01\nClimbing: 60.00\nTo collect: 105.01\n",
            $statement->render(new Member('Ana', new \DateTimeImmutable('1985-03-12')), $courses),
        );
        self::assertSame(
            "Statement for Ben\nJudo: 22.51\nClimbing: 30.00\nTo collect: 52.51\n",
            $statement->render(new Member('Ben', new \DateTimeImmutable('2016-03-12')), $courses),
        );
    }
}
