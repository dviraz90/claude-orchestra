<?php

declare(strict_types=1);

namespace Club\Member;

enum AgeGroup
{
    case Child;
    case Youth;
    case Adult;

    public static function on(\DateTimeImmutable $day, Member $member): self
    {
        $age = $member->birthDate->diff($day)->y;

        return match (true) {
            $age < 12 => self::Child,
            $age < 16 => self::Youth,
            default => self::Adult,
        };
    }
}
