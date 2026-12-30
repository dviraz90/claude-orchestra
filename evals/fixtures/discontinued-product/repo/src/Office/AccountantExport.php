<?php

declare(strict_types=1);

namespace Shop\Office;

use Shop\Product\ProductList;

final class AccountantExport
{
    public function __construct(private readonly ProductList $products)
    {
    }

    public function csv(): string
    {
        $text = "number;name;price\n";
        foreach ($this->products->all() as $product) {
            $text .= "{$product->number};{$product->name};{$product->priceCents}\n";
        }

        return $text;
    }
}
