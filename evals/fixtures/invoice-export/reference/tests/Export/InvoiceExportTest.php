<?php

declare(strict_types=1);

namespace Shop\Tests\Export;

use PHPUnit\Framework\TestCase;
use Shop\Export\ExportFailed;
use Shop\Export\InvoiceExport;
use Shop\Invoice\Invoice;
use Shop\Invoice\InvoiceLine;

final class InvoiceExportTest extends TestCase
{
    public function testRowsAndTotal(): void
    {
        $invoice = new Invoice('2026-1', new InvoiceLine('A', 2, 1250), new InvoiceLine('B', 1, 999));

        self::assertSame(
            "sku;quantity;unit_cents;total_cents\nA;2;1250;2500\nB;1;999;999\nTOTAL;;;3499\n",
            (new InvoiceExport())->to_csv($invoice),
        );
    }

    public function testInvoiceWithoutLinesIsRefused(): void
    {
        $this->expectException(ExportFailed::class);
        (new InvoiceExport())->to_csv(new Invoice('2026-2'));
    }
}
