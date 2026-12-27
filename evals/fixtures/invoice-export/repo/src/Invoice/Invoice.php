<?php

declare(strict_types=1);

namespace Shop\Invoice;

final class Invoice
{
    /** @var list<InvoiceLine> */
    public readonly array $lines;

    public function __construct(public readonly string $number, InvoiceLine ...$lines)
    {
        $this->lines = array_values($lines);
    }

    public function totalCents(): int
    {
        return array_sum(array_map(static fn (InvoiceLine $l): int => $l->totalCents(), $this->lines));
    }
}
