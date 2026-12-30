<?php

declare(strict_types=1);

namespace Club\Tests\Course;

use Club\Course\Course;
use Club\Course\CoursePoster;
use PHPUnit\Framework\TestCase;

final class CoursePosterTest extends TestCase
{
    public function testShowsNameDateAndPrice(): void
    {
        self::assertSame("Judo\nStarts on 05-10-2026\n45.01 euros\n", (new CoursePoster())->print(new Course('Judo', 4501, new \DateTimeImmutable('2026-10-05'))));
    }
}
