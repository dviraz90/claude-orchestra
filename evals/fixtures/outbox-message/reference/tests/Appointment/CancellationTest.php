<?php

declare(strict_types=1);

namespace Practice\Tests\Appointment;

use PHPUnit\Framework\TestCase;
use Practice\Appointment\Appointment;
use Practice\Appointment\Cancellation;
use Practice\Message\Outbox;

final class CancellationTest extends TestCase
{
    protected function setUp(): void
    {
        Outbox::clear();
    }

    protected function tearDown(): void
    {
        Outbox::clear();
    }

    public function testWritesToThePatient(): void
    {
        $this->cancelFor('ada@example.org');

        self::assertSame(
            [['to' => 'ada@example.org', 'text' => 'Dear Ada Bloom, your appointment on 14-04-2027 is cancelled.']],
            Outbox::all(),
        );
    }

    public function testAsksTheDeskToPhoneAPatientWithoutAnAddress(): void
    {
        $this->cancelFor('');

        self::assertSame(
            [['to' => 'desk@practice.example', 'text' => 'Please phone Ada Bloom: the appointment on 14-04-2027 is cancelled.']],
            Outbox::all(),
        );
    }

    private function cancelFor(string $email): void
    {
        (new Cancellation())->cancel(new Appointment('Ada Bloom', $email, new \DateTimeImmutable('2027-04-14')));
    }
}
