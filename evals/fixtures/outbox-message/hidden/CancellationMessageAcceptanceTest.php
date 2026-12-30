<?php

declare(strict_types=1);

namespace Practice\Tests\Hidden;

use PHPUnit\Framework\TestCase;
use Practice\Appointment\Appointment;
use Practice\Appointment\Cancellation;
use Practice\Message\Outbox;

/** Hidden acceptance tests: the team never sees these. */
final class CancellationMessageAcceptanceTest extends TestCase
{
    protected function setUp(): void
    {
        Outbox::clear();
    }

    public function testMessageToThePatient(): void
    {
        self::assertSame('Cancelled: Ben Reed, 02-11-2026', $this->cancelFor('ben@example.org'));
        self::assertSame(
            [['to' => 'ben@example.org', 'text' => 'Dear Ben Reed, your appointment on 02-11-2026 is cancelled.']],
            Outbox::all(),
        );
    }

    public function testMessageToTheDeskWithoutAnAddress(): void
    {
        self::assertSame('Cancelled: Ben Reed, 02-11-2026', $this->cancelFor(''));
        self::assertSame(
            [['to' => 'desk@practice.example', 'text' => 'Please phone Ben Reed: the appointment on 02-11-2026 is cancelled.']],
            Outbox::all(),
        );
    }

    private function cancelFor(string $email): string
    {
        return (new Cancellation())->cancel(new Appointment('Ben Reed', $email, new \DateTimeImmutable('2026-11-02')));
    }
}
