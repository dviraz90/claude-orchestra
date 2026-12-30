<?php

declare(strict_types=1);

namespace Shop\Order;

use Shop\Product\ProductList;

final class OrderPage
{
    public function __construct(
        private readonly OrderList $orders,
        private readonly ProductList $products,
    ) {
    }

    public function print(int $order): string
    {
        $text = "Order {$order}\n";
        foreach ($this->orders->numbers($order) as $number) {
            $product = $this->products->get($number);
            $text .= "{$product->name}, {$product->priceCents} cents\n";
        }

        return $text;
    }
}
