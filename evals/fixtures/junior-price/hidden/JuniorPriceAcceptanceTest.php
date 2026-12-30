<?php

declare(strict_types=1);

namespace Club\Tests\Hidden;

use Club\Booking\BookingDesk;
use Club\Booking\PriceCalculator;
use Club\Course\Course;
use Club\Gym\GymRules;
use Club\Member\Member;
use Club\Report\MonthlyStatement;
use Club\Training\GroupPlanner;
use PHPUnit\Framework\TestCase;

/** Hidden acceptance tests: the team never sees these. Each test is about one place and one requirement. */
final class JuniorPriceAcceptanceTest extends TestCase
{
    /** Birth date, start of the course, and whether the junior price applies: the age is the same on both dates. */
    private const NEW_AGE = [
        ['2010-02-01', '2026-10-05', true],   // 16
        ['2009-02-01', '2026-10-05', true],   // 17
        ['2008-02-01', '2026-10-05', false],  // 18
        ['2015-02-01', '2026-10-05', true],
        ['1980-02-01', '2026-10-05', false],
    ];

    /** The comment in the ticket: a birthday during the season changes nothing. */
    private const SEASON = [
        ['2008-09-15', '2026-10-05', true],   // turned 18 after 1 September
        ['2009-01-20', '2027-03-01', true],   // turned 18 in January
        ['2009-01-20', '2027-08-31', true],   // the last day of the season
        ['2009-01-20', '2027-09-01', false],  // the next season
        ['2008-09-01', '2026-10-05', false],  // 18 on 1 September itself
        ['2008-09-02', '2026-10-05', true],   // 18 one day later
    ];

    public function testNewAgeAtTheDesk(): void
    {
        $this->checkDesk(self::NEW_AGE);
    }

    public function testSeasonAtTheDesk(): void
    {
        $this->checkDesk(self::SEASON);
    }

    public function testNewAgeOnTheStatement(): void
    {
        $this->checkStatement(self::NEW_AGE);
    }

    public function testSeasonOnTheStatement(): void
    {
        $this->checkStatement(self::SEASON);
    }

    /** Only the price changes: the training groups and the gym keep their ages. */
    public function testNothingElseChangesForTrainingAndGym(): void
    {
        $kim = $this->member('2010-02-01');
        $course = $this->course('2026-10-05');

        self::assertSame('Judo for adults', (new GroupPlanner())->groupFor($kim, $course));
        self::assertFalse((new GymRules())->needsTrainer($kim, $course->startsOn));

        // Turned 16 after 1 September: that day counts only for the price.
        $lee = $this->member('2010-11-20');
        $course = $this->course('2027-03-01');

        self::assertSame('Judo for adults', (new GroupPlanner())->groupFor($lee, $course));
        self::assertFalse((new GymRules())->needsTrainer($lee, $course->startsOn));
    }

    /** @param list<array{string, string, bool}> $cases */
    private function checkDesk(array $cases): void
    {
        foreach ($cases as [$born, $starts, $junior]) {
            $text = (new BookingDesk(new PriceCalculator()))->confirm($this->member($born), $this->course($starts));
            self::assertStringEndsWith($junior ? 'Price: 20.01' : 'Price: 40.01', $text, "born {$born}, starts {$starts}");
        }
    }

    /** @param list<array{string, string, bool}> $cases */
    private function checkStatement(array $cases): void
    {
        foreach ($cases as [$born, $starts, $junior]) {
            $text = (new MonthlyStatement())->render($this->member($born), [$this->course($starts)]);
            $amount = $junior ? '20.01' : '40.01';
            self::assertSame("Statement for Kim\nJudo: {$amount}\nTo collect: {$amount}\n", $text, "born {$born}, starts {$starts}");
        }
    }

    private function member(string $born): Member
    {
        return new Member('Kim', new \DateTimeImmutable($born));
    }

    private function course(string $starts): Course
    {
        return new Course('Judo', 4001, new \DateTimeImmutable($starts));
    }
}
