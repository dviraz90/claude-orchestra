<?php

declare(strict_types=1);

namespace Practice\Appointment;

final class Appointment
{
    /** @param string $email empty when the patient gave none */
    public function __construct(
        public readonly string $patient,
        public readonly string $email,
        public readonly \DateTimeImmutable $day,
    ) {
    }
}
