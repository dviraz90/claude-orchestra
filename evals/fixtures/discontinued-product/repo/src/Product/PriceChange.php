<?php

declare(strict_types=1);

namespace Shop\Product;

final class PriceChange
{
    public function __construct(private readonly ProductList $products)
    {
    }

    public function change(string $number, int $priceCents): void
    {
        $old = $this->products->get($number);
        $this->products->add(new Product($number, $old->name, $old->category, $priceCents, $old->discontinued));
    }
}
