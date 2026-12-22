<?php

declare(strict_types=1);

namespace Shop\Pricing;

use Shop\Cart\Cart;

final class OrderTotal
{
    public const FREE_SHIPPING_FROM_CENTS = 20000;
    public const SHIPPING_CENTS = 1500;

    public function calculate(Cart $cart): TotalBreakdown
    {
        $subtotal = $cart->subtotalCents();
        $shipping = ($subtotal === 0 || $subtotal >= self::FREE_SHIPPING_FROM_CENTS) ? 0 : self::SHIPPING_CENTS;

        return new TotalBreakdown($subtotal, $shipping, $subtotal + $shipping);
    }
}
