<?php

declare(strict_types=1);

namespace Shop\Search;

use Shop\Product\ProductList;

final class SearchPage
{
    public function __construct(private readonly ProductList $products)
    {
    }

    public function print(string $words): string
    {
        $text = '';
        foreach ($this->products->forSale() as $product) {
            if (stripos($product->name, $words) !== false) {
                $text .= "{$product->name} in {$product->category}\n";
            }
        }

        return $text === '' ? "Nothing found.\n" : $text;
    }
}
