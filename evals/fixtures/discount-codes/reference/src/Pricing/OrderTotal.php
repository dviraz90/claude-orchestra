<?php

declare(strict_types=1);

namespace Shop\Pricing;

use Shop\Cart\Cart;
use Shop\Discount\DiscountCodeRepository;
use Shop\Discount\InvalidDiscountCode;

final class OrderTotal
{
    public const FREE_SHIPPING_FROM_CENTS = 20000;
    public const SHIPPING_CENTS = 1500;

    public function __construct(private readonly ?DiscountCodeRepository $codes = null)
    {
    }

    public function calculate(Cart $cart, ?string $code = null, ?\DateTimeImmutable $now = null): TotalBreakdown
    {
        $subtotal = $cart->subtotalCents();
        $discount = 0;

        if ($code !== null) {
            $found = $this->codes?->findByCode($code);
            if ($found === null) {
                throw InvalidDiscountCode::unknown($code);
            }
            if ($found->isExpired($now ?? new \DateTimeImmutable())) {
                throw InvalidDiscountCode::expired($code);
            }
            $discount = $found->discountFor($subtotal);
        }

        $discounted = $subtotal - $discount;
        $shipping = ($discounted === 0 || $discounted >= self::FREE_SHIPPING_FROM_CENTS) ? 0 : self::SHIPPING_CENTS;

        return new TotalBreakdown($subtotal, $shipping, $discounted + $shipping, $discount);
    }
}
