<?php

declare(strict_types=1);

namespace Club\Tests\Report;

use Club\Course\Course;
use Club\Member\Member;
use Club\Report\MonthlyStatement;
use PHPUnit\Framework\TestCase;

final class JuniorStatementTest extends TestCase
{
    public function testCollectsTheJuniorPrice(): void
    {
        $spring = new Course('Judo', 4000, new \DateTimeImmutable('2027-03-01'));

        self::assertSame(
            "Statement for Cleo\nJudo: 20.00\nTo collect: 20.00\n",
            (new MonthlyStatement())->render(new Member('Cleo', new \DateTimeImmutable('2009-01-20')), [$spring]),
        );
    }
}
