<?php

declare(strict_types=1);

namespace Shop\Stock;

use Shop\Product\Product;

final class ShelfLabel
{
    public function print(Product $product): string
    {
        return "{$product->number}\n" . strtoupper($product->name) . "\n";
    }
}
