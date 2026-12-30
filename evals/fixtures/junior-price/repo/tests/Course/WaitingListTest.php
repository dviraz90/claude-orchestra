<?php

declare(strict_types=1);

namespace Club\Tests\Course;

use Club\Course\Course;
use Club\Course\WaitingList;
use Club\Member\Member;
use PHPUnit\Framework\TestCase;

final class WaitingListTest extends TestCase
{
    public function testFirstComeFirstServed(): void
    {
        $judo = new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05'));
        $list = new WaitingList();
        $list->add($judo, new Member('Ben', new \DateTimeImmutable('2016-03-12')));
        $list->add($judo, new Member('Ana', new \DateTimeImmutable('1985-03-12')));

        self::assertSame('Ben', $list->next($judo)?->name);
        self::assertNull($list->next(new Course('Chess', 2000, new \DateTimeImmutable('2026-03-02'))));
    }
}
