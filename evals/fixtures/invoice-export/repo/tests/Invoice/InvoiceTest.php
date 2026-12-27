<?php

declare(strict_types=1);

namespace Shop\Tests\Invoice;

use PHPUnit\Framework\TestCase;
use Shop\Invoice\Invoice;
use Shop\Invoice\InvoiceLine;

final class InvoiceTest extends TestCase
{
    public function testTotalSumsTheLines(): void
    {
        $invoice = new Invoice('2026-1', new InvoiceLine('A', 2, 1250), new InvoiceLine('B', 1, 999));

        self::assertSame(3499, $invoice->totalCents());
    }

    public function testQuantityMustBePositive(): void
    {
        $this->expectException(\InvalidArgumentException::class);
        new InvoiceLine('A', 0, 100);
    }
}
