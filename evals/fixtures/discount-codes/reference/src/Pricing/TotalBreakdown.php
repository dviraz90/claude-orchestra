<?php

declare(strict_types=1);

namespace Shop\Pricing;

final class TotalBreakdown
{
    public function __construct(
        public readonly int $subtotalCents,
        public readonly int $shippingCents,
        public readonly int $totalCents,
        public readonly int $discountCents = 0,
    ) {
    }
}
