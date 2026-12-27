# Invoices

`Shop\Invoice\Invoice` holds a number and its lines. `totalCents()` is the sum of the lines.

All amounts are integers in cents.

## CSV export

`Shop\Export\InvoiceExport::to_csv()` returns a header row, one row per line and a `TOTAL` row, separated
by `;`. It throws `ExportFailed` for an invoice without lines (`empty`) or a SKU that contains `;` or a
line break (`bad_sku`).
