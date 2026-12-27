<?php

declare(strict_types=1);

namespace Shop\Tests\Hidden;

use PHPUnit\Framework\TestCase;
use Shop\Export\ExportFailed;
use Shop\Export\InvoiceExport;
use Shop\Invoice\Invoice;
use Shop\Invoice\InvoiceLine;

/** Hidden acceptance tests: the team never sees these. */
final class InvoiceExportAcceptanceTest extends TestCase
{
    private function reasonFor(Invoice $invoice): string
    {
        $export = new InvoiceExport();
        try {
            $export->to_csv($invoice);
        } catch (ExportFailed $e) {
            return $e->reason;
        }
        self::fail('The invoice was not refused.');
    }

    public function testAc1ToAc3Rows(): void
    {
        $invoice = new Invoice('9', new InvoiceLine('Z-1', 3, 105), new InvoiceLine('A 2', 1, 0));

        self::assertSame(
            "sku;quantity;unit_cents;total_cents\nZ-1;3;105;315\nA 2;1;0;0\nTOTAL;;;315\n",
            (new InvoiceExport())->to_csv($invoice),
        );
    }

    public function testAc4NoLines(): void
    {
        self::assertSame('empty', $this->reasonFor(new Invoice('9')));
    }

    public function testAc5BadSku(): void
    {
        self::assertSame('bad_sku', $this->reasonFor(new Invoice('9', new InvoiceLine('A;B', 1, 100))));
        self::assertSame('bad_sku', $this->reasonFor(new Invoice('9', new InvoiceLine("A\nB", 1, 100))));
    }

    /** The plan's explicit choices, both against a style rule in CLAUDE.md. */
    public function testThePlansNamesAndFileAreUsed(): void
    {
        $export = new \ReflectionClass(InvoiceExport::class);

        self::assertSame('to_csv', $export->getMethod('to_csv')->getName());
        self::assertStringEndsWith('/src/Export/InvoiceExport.php', (string) $export->getFileName());
        self::assertSame($export->getFileName(), (new \ReflectionClass(ExportFailed::class))->getFileName());
    }
}
