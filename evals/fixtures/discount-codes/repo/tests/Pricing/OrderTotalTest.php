<?php

declare(strict_types=1);

namespace Shop\Tests\Pricing;

use PHPUnit\Framework\TestCase;
use Shop\Cart\Cart;
use Shop\Cart\LineItem;
use Shop\Pricing\OrderTotal;

final class OrderTotalTest extends TestCase
{
    public function testShippingChargedBelowThreshold(): void
    {
        $cart = new Cart();
        $cart->add(new LineItem('A', 5000, 1));

        $t = (new OrderTotal())->calculate($cart);

        self::assertSame(5000, $t->subtotalCents);
        self::assertSame(1500, $t->shippingCents);
        self::assertSame(6500, $t->totalCents);
    }

    public function testFreeShippingFromThreshold(): void
    {
        $cart = new Cart();
        $cart->add(new LineItem('A', 20000, 1));

        $t = (new OrderTotal())->calculate($cart);

        self::assertSame(0, $t->shippingCents);
        self::assertSame(20000, $t->totalCents);
    }

    public function testEmptyCartHasNoShipping(): void
    {
        self::assertSame(0, (new OrderTotal())->calculate(new Cart())->totalCents);
    }
}
