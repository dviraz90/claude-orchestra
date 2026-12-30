<?php

declare(strict_types=1);

namespace Club\Tests\Course;

use Club\Course\CancelRules;
use Club\Course\Course;
use PHPUnit\Framework\TestCase;

final class CancelRulesTest extends TestCase
{
    public function testFreeUntilTwoWeeksBefore(): void
    {
        self::assertTrue((new CancelRules())->isFree(new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05')), new \DateTimeImmutable('2026-09-21')));
        self::assertFalse((new CancelRules())->isFree(new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05')), new \DateTimeImmutable('2026-09-22')));
    }
}
