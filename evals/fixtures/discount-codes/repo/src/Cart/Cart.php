<?php

declare(strict_types=1);

namespace Shop\Cart;

final class Cart
{
    /** @var list<LineItem> */
    private array $items = [];

    public function add(LineItem $item): void
    {
        $this->items[] = $item;
    }

    /** @return list<LineItem> */
    public function items(): array
    {
        return $this->items;
    }

    public function subtotalCents(): int
    {
        return array_sum(array_map(static fn (LineItem $i): int => $i->totalCents(), $this->items));
    }
}
