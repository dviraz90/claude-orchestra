<?php

declare(strict_types=1);

namespace Practice\Report;

use Practice\Message\Outbox;

final class DailyReport
{
    public function print(): string
    {
        $messages = Outbox::all();
        $people = count(array_unique(array_column($messages, 'to')));

        return sprintf("Messages today: %d, to %d people\n", count($messages), $people);
    }
}
