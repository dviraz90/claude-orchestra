<?php

declare(strict_types=1);

namespace Club\Tests\Report;

use Club\Course\Course;
use Club\Report\PriceRange;
use PHPUnit\Framework\TestCase;

final class PriceRangeTest extends TestCase
{
    public function testShowsLowestAndHighest(): void
    {
        self::assertSame("From 20.00 to 45.01 euros\n", (new PriceRange())->print([new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05')), new Course('Chess', 2000, new \DateTimeImmutable('2026-03-02'))]));
    }
}
