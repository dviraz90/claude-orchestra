<?php

declare(strict_types=1);

namespace Practice\Tests\Report;

use PHPUnit\Framework\TestCase;
use Practice\Message\Outbox;
use Practice\Report\DailyReport;

final class DailyReportTest extends TestCase
{
    public function testCountsMessagesAndPeople(): void
    {
        Outbox::add('ada@example.org', 'Your bill is ready.');
        Outbox::add('ada@example.org', 'See you tomorrow.');
        Outbox::add('ben@example.org', 'See you tomorrow.');

        self::assertSame("Messages today: 3, to 2 people\n", (new DailyReport())->print());
    }
}
