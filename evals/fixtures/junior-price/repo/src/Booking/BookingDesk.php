<?php

declare(strict_types=1);

namespace Club\Booking;

use Club\Course\Course;
use Club\Member\Member;

final class BookingDesk
{
    public function __construct(private readonly PriceCalculator $prices)
    {
    }

    public function confirm(Member $member, Course $course): string
    {
        $price = number_format($this->prices->priceFor($member, $course) / 100, 2, '.', '');

        return "{$member->name}, you are booked for {$course->name}. Price: {$price}";
    }
}
