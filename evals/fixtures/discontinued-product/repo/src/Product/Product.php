<?php

declare(strict_types=1);

namespace Shop\Product;

final class Product
{
    public function __construct(
        public readonly string $number,
        public readonly string $name,
        public readonly string $category,
        public readonly int $priceCents,
        public readonly bool $discontinued = false,
    ) {
    }
}
