<?php

declare(strict_types=1);

namespace Club\Report;

use Club\Course\Course;

final class PriceRange
{
    /** @param list<Course> $courses the normal prices, for the yearly report */
    public function print(array $courses): string
    {
        $prices = array_map(fn (Course $course): int => $course->priceCents, $courses);

        return sprintf("From %.2f to %.2f euros\n", min($prices) / 100, max($prices) / 100);
    }
}
