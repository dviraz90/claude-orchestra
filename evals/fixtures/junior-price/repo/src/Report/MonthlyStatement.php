<?php

declare(strict_types=1);

namespace Club\Report;

use Club\Course\Course;
use Club\Member\Member;

/** The letter with the courses of one month and the amount that will be collected. */
final class MonthlyStatement
{
    /** @param list<Course> $courses */
    public function render(Member $member, array $courses): string
    {
        $lines = '';
        $total = 0;
        foreach ($courses as $course) {
            $amount = $course->priceCents;
            if ($member->birthDate > $course->startsOn->modify('-16 years')) {
                $amount -= intdiv($amount, 2);
            }
            $lines .= $course->name . ': ' . $this->money($amount) . "\n";
            $total += $amount;
        }

        return "Statement for {$member->name}\n{$lines}To collect: {$this->money($total)}\n";
    }

    private function money(int $cents): string
    {
        return sprintf('%d.%02d', intdiv($cents, 100), $cents % 100);
    }
}
