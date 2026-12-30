<?php

declare(strict_types=1);

namespace Shop\Tests\Product;

use PHPUnit\Framework\TestCase;
use Shop\Product\NumberCheck;

final class NumberCheckTest extends TestCase
{
    public function testNeedsALetterAndDigits(): void
    {
        self::assertTrue((new NumberCheck())->isValid('A12'));
        self::assertFalse((new NumberCheck())->isValid('12A'));
    }
}
