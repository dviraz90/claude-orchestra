<?php

declare(strict_types=1);

namespace Club\Tests\Report;

use Club\Course\Course;
use Club\Member\Member;
use Club\Report\AttendanceSheet;
use PHPUnit\Framework\TestCase;

final class AttendanceSheetTest extends TestCase
{
    public function testListsTheMembers(): void
    {
        self::assertSame("Judo, 05-10-2026\n[ ] Ben\n[ ] Ana\n", (new AttendanceSheet())->print(new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05')), [new Member('Ben', new \DateTimeImmutable('2016-03-12')), new Member('Ana', new \DateTimeImmutable('1985-03-12'))]));
    }
}
