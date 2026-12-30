<?php

declare(strict_types=1);

namespace Club\Tests\Training;

use Club\Course\Course;
use Club\Member\Member;
use Club\Training\GroupPlanner;
use PHPUnit\Framework\TestCase;

final class GroupPlannerTest extends TestCase
{
    public function testGroups(): void
    {
        $judo = new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05'));
        $planner = new GroupPlanner();

        self::assertSame('Judo for children', $planner->groupFor(new Member('Ben', new \DateTimeImmutable('2016-03-12')), $judo));
        self::assertSame('Judo for adults', $planner->groupFor(new Member('Ana', new \DateTimeImmutable('1985-03-12')), $judo));
    }
}
