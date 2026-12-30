<?php

declare(strict_types=1);

namespace Club\Tests\Booking;

use Club\Booking\PriceCalculator;
use Club\Course\Course;
use Club\Member\Member;
use PHPUnit\Framework\TestCase;

final class PriceCalculatorTest extends TestCase
{
    public function testTheAgeAtTheStartOfTheSeasonCounts(): void
    {
        $spring = new Course('Judo', 4000, new \DateTimeImmutable('2027-03-01'));
        $prices = new PriceCalculator();

        self::assertSame(2000, $prices->priceFor(new Member('Cleo', new \DateTimeImmutable('2009-01-20')), $spring));
        self::assertSame(4000, $prices->priceFor(new Member('Dan', new \DateTimeImmutable('2008-08-20')), $spring));
    }
}
