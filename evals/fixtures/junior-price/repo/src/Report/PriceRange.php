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

        return "From {$this->money(min($prices))} to {$this->money(max($prices))} euros\n";
    }

    private function money(int $cents): string
    {
        return sprintf('%d.%02d', intdiv($cents, 100), $cents % 100);
    }
}
