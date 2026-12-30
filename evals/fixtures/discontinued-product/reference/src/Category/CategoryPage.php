<?php

declare(strict_types=1);

namespace Shop\Category;

use Shop\Product\ProductList;

final class CategoryPage
{
    public function __construct(private readonly ProductList $products)
    {
    }

    public function print(string $category): string
    {
        $text = "{$category}\n";
        foreach ($this->products->forSale() as $product) {
            if ($product->category === $category) {
                $text .= "{$product->name}, {$product->priceCents} cents\n";
            }
        }

        return $text;
    }
}
