<?php

declare(strict_types=1);

namespace Shop\Office;

use Shop\Product\Product;
use Shop\Product\ProductList;

final class PriceCheck
{
    public function __construct(private readonly ProductList $products)
    {
    }

    /** @return list<string> the numbers of products that were entered without a price */
    public function withoutPrice(): array
    {
        $found = array_filter($this->products->all(), fn (Product $product): bool => $product->priceCents === 0);

        return array_values(array_map(fn (Product $product): string => $product->number, $found));
    }
}
