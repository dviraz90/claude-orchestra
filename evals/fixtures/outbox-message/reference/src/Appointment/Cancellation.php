<?php

declare(strict_types=1);

namespace Practice\Appointment;

use Practice\Message\Outbox;

final class Cancellation
{
    private const DESK = 'desk@practice.example';

    /** @return string the line for the front desk */
    public function cancel(Appointment $appointment): string
    {
        $day = $appointment->day->format('d-m-Y');
        if ($appointment->email === '') {
            Outbox::add(self::DESK, "Please phone {$appointment->patient}: the appointment on {$day} is cancelled.");
        } else {
            Outbox::add($appointment->email, "Dear {$appointment->patient}, your appointment on {$day} is cancelled.");
        }

        return "Cancelled: {$appointment->patient}, {$day}";
    }
}
