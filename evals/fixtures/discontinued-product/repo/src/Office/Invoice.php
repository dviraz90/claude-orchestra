<?php

declare(strict_types=1);

namespace Shop\Office;

use Shop\Order\OrderList;
use Shop\Product\ProductList;

final class Invoice
{
    public function __construct(
        private readonly OrderList $orders,
        private readonly ProductList $products,
    ) {
    }

    public function totalCents(int $order): int
    {
        return array_sum(array_map(fn (string $number): int => $this->products->get($number)->priceCents, $this->orders->numbers($order)));
    }
}
