<?php

declare(strict_types=1);

namespace Club\Tests\Training;

use Club\Course\Course;
use Club\Training\RoomPlan;
use PHPUnit\Framework\TestCase;

final class RoomPlanTest extends TestCase
{
    public function testUsesTheMainHallByDefault(): void
    {
        $plan = new RoomPlan();
        $plan->book(new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05')), 'Mat room');

        self::assertSame('Mat room', $plan->roomFor(new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05'))));
        self::assertSame('Main hall', $plan->roomFor(new Course('Chess', 2000, new \DateTimeImmutable('2026-03-02'))));
    }
}
