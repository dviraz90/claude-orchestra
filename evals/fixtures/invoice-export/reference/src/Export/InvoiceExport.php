<?php

declare(strict_types=1);

namespace Shop\Export;

use Shop\Invoice\Invoice;

final class InvoiceExport
{
    public function to_csv(Invoice $invoice): string
    {
        if ($invoice->lines === []) {
            throw new ExportFailed('empty');
        }
        $rows = ['sku;quantity;unit_cents;total_cents'];
        foreach ($invoice->lines as $line) {
            if (preg_match('/[;\r\n]/', $line->sku) === 1) {
                throw new ExportFailed('bad_sku');
            }
            $rows[] = implode(';', [$line->sku, $line->quantity, $line->unitCents, $line->totalCents()]);
        }
        $rows[] = 'TOTAL;;;' . $invoice->totalCents();

        return implode("\n", $rows) . "\n";
    }
}

final class ExportFailed extends \RuntimeException
{
    public function __construct(public readonly string $reason)
    {
        parent::__construct("The invoice can't be exported: {$reason}.");
    }
}
