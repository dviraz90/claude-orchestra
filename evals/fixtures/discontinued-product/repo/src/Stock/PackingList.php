<?php

declare(strict_types=1);

namespace Shop\Stock;

use Shop\Order\OrderList;
use Shop\Product\ProductList;

final class PackingList
{
    public function __construct(
        private readonly OrderList $orders,
        private readonly ProductList $products,
    ) {
    }

    /** What the stock room puts in the box. */
    public function print(int $order): string
    {
        $text = "Pack for order {$order}\n";
        foreach ($this->orders->numbers($order) as $number) {
            $text .= "[ ] {$this->products->get($number)->name}\n";
        }

        return $text;
    }
}
