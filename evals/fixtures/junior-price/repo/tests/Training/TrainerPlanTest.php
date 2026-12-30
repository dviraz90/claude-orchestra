<?php

declare(strict_types=1);

namespace Club\Tests\Training;

use Club\Course\Course;
use Club\Training\TrainerPlan;
use PHPUnit\Framework\TestCase;

final class TrainerPlanTest extends TestCase
{
    public function testListsTheCourses(): void
    {
        self::assertSame("Ruth: Judo, Chess\n", (new TrainerPlan())->print('Ruth', [new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05')), new Course('Chess', 2000, new \DateTimeImmutable('2026-03-02'))]));
    }
}
