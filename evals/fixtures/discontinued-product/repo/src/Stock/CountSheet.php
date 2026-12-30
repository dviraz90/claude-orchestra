<?php

declare(strict_types=1);

namespace Shop\Stock;

use Shop\Product\ProductList;

final class CountSheet
{
    public function __construct(private readonly ProductList $products)
    {
    }

    /** For the yearly count of the stock room. */
    public function print(): string
    {
        return implode('', array_map(fn ($product): string => "{$product->number} {$product->name}: ____\n", $this->products->all()));
    }
}
