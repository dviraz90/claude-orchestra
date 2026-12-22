<?php

declare(strict_types=1);

namespace Shop\Tests\Discount;

use PHPUnit\Framework\TestCase;
use Shop\Discount\DiscountCode;

final class DiscountCodeTest extends TestCase
{
    public function testDiscountRoundsDownAndCaps(): void
    {
        self::assertSame(1499, (new DiscountCode('SAVE15', 15))->discountFor(9999));
        self::assertSame(2000, (new DiscountCode('HALF', 50, 2000))->discountFor(30000));
    }

    public function testRejectsInvalidPercent(): void
    {
        $this->expectException(\InvalidArgumentException::class);
        new DiscountCode('SAVE10', 0);
    }
}
