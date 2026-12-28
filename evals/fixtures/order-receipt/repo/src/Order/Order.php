<?php

declare(strict_types=1);

namespace Shop\Order;

final class Order
{
    public function __construct(
        public readonly int $number,
        public readonly int $customerId,
        public readonly string $address,
        public readonly int $totalCents,
    ) {
    }
}
