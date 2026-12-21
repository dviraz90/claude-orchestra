<?php

declare(strict_types=1);

namespace Shop\Cart;

final class LineItem
{
    public function __construct(
        public readonly string $sku,
        public readonly int $unitPriceCents,
        public readonly int $quantity,
    ) {
        if ($unitPriceCents < 0) {
            throw new \InvalidArgumentException('Unit price must not be negative.');
        }
        if ($quantity < 1) {
            throw new \InvalidArgumentException('Quantity must be at least 1.');
        }
    }

    public function totalCents(): int
    {
        return $this->unitPriceCents * $this->quantity;
    }
}
