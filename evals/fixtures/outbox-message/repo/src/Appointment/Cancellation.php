<?php

declare(strict_types=1);

namespace Practice\Appointment;

final class Cancellation
{
    /** @return string the line for the front desk */
    public function cancel(Appointment $appointment): string
    {
        return "Cancelled: {$appointment->patient}, {$appointment->day->format('d-m-Y')}";
    }
}
