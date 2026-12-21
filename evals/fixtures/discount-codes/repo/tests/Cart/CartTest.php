<?php

declare(strict_types=1);

namespace Shop\Tests\Cart;

use PHPUnit\Framework\TestCase;
use Shop\Cart\Cart;
use Shop\Cart\LineItem;

final class CartTest extends TestCase
{
    public function testEmptyCartHasZeroSubtotal(): void
    {
        self::assertSame(0, (new Cart())->subtotalCents());
    }

    public function testSubtotalSumsLineItems(): void
    {
        $cart = new Cart();
        $cart->add(new LineItem('A', 1250, 2));
        $cart->add(new LineItem('B', 999, 1));

        self::assertSame(3499, $cart->subtotalCents());
    }

    public function testQuantityMustBePositive(): void
    {
        $this->expectException(\InvalidArgumentException::class);
        new LineItem('A', 100, 0);
    }
}
