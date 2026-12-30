<?php

declare(strict_types=1);

namespace Shop\Home;

use Shop\Product\Product;

final class Window
{
    /** @var array<string, string> */
    private array $lines = [];

    public function show(Product $product): void
    {
        $this->lines[$product->number] = "{$product->name}, now {$product->priceCents} cents";
    }

    /** @return array<string, string> */
    public function lines(): array
    {
        return $this->lines;
    }
}
