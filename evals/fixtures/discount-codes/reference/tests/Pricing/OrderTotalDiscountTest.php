<?php

declare(strict_types=1);

namespace Shop\Tests\Pricing;

use PHPUnit\Framework\TestCase;
use Shop\Cart\Cart;
use Shop\Cart\LineItem;
use Shop\Discount\DiscountCode;
use Shop\Discount\InMemoryDiscountCodeRepository;
use Shop\Pricing\OrderTotal;

final class OrderTotalDiscountTest extends TestCase
{
    public function testAppliesCodeBeforeShipping(): void
    {
        $cart = new Cart();
        $cart->add(new LineItem('A', 10000, 1));
        $t = (new OrderTotal(new InMemoryDiscountCodeRepository(new DiscountCode('TENOFF', 10))))
            ->calculate($cart, 'TENOFF', new \DateTimeImmutable('2026-01-01'));

        self::assertSame([10000, 1000, 1500, 10500], [$t->subtotalCents, $t->discountCents, $t->shippingCents, $t->totalCents]);
    }
}
