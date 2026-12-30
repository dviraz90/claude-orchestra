<?php

declare(strict_types=1);

namespace Club\Gym;

use Club\Member\AgeGroup;
use Club\Member\Member;

final class GymRules
{
    /** Children and youth train with weights only next to a trainer. */
    public function needsTrainer(Member $member, \DateTimeImmutable $day): bool
    {
        return AgeGroup::on($day, $member) !== AgeGroup::Adult;
    }
}
