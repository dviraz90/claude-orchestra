<?php

declare(strict_types=1);

namespace Club\Tests\Gym;

use Club\Gym\GymRules;
use Club\Member\Member;
use PHPUnit\Framework\TestCase;

final class GymRulesTest extends TestCase
{
    public function testOnlyAdultsTrainAlone(): void
    {
        $day = new \DateTimeImmutable('2026-10-05');

        self::assertTrue((new GymRules())->needsTrainer(new Member('Ben', new \DateTimeImmutable('2016-03-12')), $day));
        self::assertFalse((new GymRules())->needsTrainer(new Member('Ana', new \DateTimeImmutable('1985-03-12')), $day));
    }
}
