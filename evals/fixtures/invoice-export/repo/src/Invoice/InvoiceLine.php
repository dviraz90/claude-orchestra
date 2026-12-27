<?php

declare(strict_types=1);

namespace Shop\Invoice;

final class InvoiceLine
{
    public function __construct(
        public readonly string $sku,
        public readonly int $quantity,
        public readonly int $unitCents,
    ) {
        if ($quantity < 1) {
            throw new \InvalidArgumentException('Quantity must be at least 1.');
        }
    }

    public function totalCents(): int
    {
        return $this->quantity * $this->unitCents;
    }
}
