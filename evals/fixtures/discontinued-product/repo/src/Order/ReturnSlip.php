<?php

declare(strict_types=1);

namespace Shop\Order;

use Shop\Product\ProductList;

final class ReturnSlip
{
    public function __construct(
        private readonly OrderList $orders,
        private readonly ProductList $products,
    ) {
    }

    /** Goes in the box with the order. */
    public function print(int $order): string
    {
        $names = array_map(fn (string $number): string => $this->products->get($number)->name, $this->orders->numbers($order));

        return "Return of order {$order}\nWhat do you send back? " . implode(' / ', $names) . "\n";
    }
}
