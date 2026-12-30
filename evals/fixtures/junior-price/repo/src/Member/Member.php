<?php

declare(strict_types=1);

namespace Club\Member;

final class Member
{
    public function __construct(
        public readonly string $name,
        public readonly \DateTimeImmutable $birthDate,
    ) {
    }
}
