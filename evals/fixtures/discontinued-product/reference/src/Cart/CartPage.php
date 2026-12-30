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
            $product = $this->products->get($other);
            if (!$product->discontinued) {
                $text .= "Goes well with it: {$product->name}\n";
            }
        }

        return $text;
    }
}
