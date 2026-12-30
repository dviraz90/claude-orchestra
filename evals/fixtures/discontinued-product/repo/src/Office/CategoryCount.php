<?php

declare(strict_types=1);

namespace Shop\Office;

use Shop\Product\ProductList;

final class CategoryCount
{
    public function __construct(private readonly ProductList $products)
    {
    }

    /** @return array<string, int> for the yearly report */
    public function count(): array
    {
        return array_count_values(array_map(fn ($product): string => $product->category, $this->products->all()));
    }
}
