<?php

declare(strict_types=1);

namespace Club\Tests\Booking;

use Club\Booking\BookingDesk;
use Club\Booking\PriceCalculator;
use Club\Course\Course;
use Club\Member\Member;
use PHPUnit\Framework\TestCase;

final class BookingDeskTest extends TestCase
{
    public function testAdultsPayTheFullPriceAndChildrenHalf(): void
    {
        $desk = new BookingDesk(new PriceCalculator());
        $course = new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05'));

        self::assertSame(
            'Ana, you are booked for Judo. Price: 45.01',
            $desk->confirm(new Member('Ana', new \DateTimeImmutable('1985-03-12')), $course),
        );
        self::assertSame(
            'Ben, you are booked for Judo. Price: 22.51',
            $desk->confirm(new Member('Ben', new \DateTimeImmutable('2016-03-12')), $course),
        );
    }
}
