<?php

declare(strict_types=1);

namespace Shop\Cart;

use Shop\Order\OrderList;
use Shop\Product\ProductList;

final class CartPage
{
    public function __construct(
        private readonly ProductList $products,
        private readonly OrderList $orders,
    ) {
    }

    public function print(string $number): string
    {
        $text = "In your cart: {$this->products->get($number)->name}\n";
        foreach ($this->orders->boughtWith($number) as $other) {
            $text .= "Goes well with it: {$this->products->get($other)->name}\n";
        }

        return $text;
    }
}
