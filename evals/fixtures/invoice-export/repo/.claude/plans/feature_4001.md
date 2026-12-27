# 4001: Export an invoice as CSV
Spec: ticket 4001 (below) · Status: approved (2026-12-21)

**Ticket 4001.** The bookkeeper imports invoices from a CSV file. Give the shop one class that turns an
invoice into that text, and refuses an invoice the import can't read.

## Acceptance criteria
- AC1 The first row is `sku;quantity;unit_cents;total_cents`, then one row per line in the invoice's order.
- AC2 The last row is `TOTAL;;;<total in cents>`.
- AC3 Every row ends with `\n`, also the last one.
- AC4 An invoice without lines throws `ExportFailed` with `reason === 'empty'`.
- AC5 A SKU that contains `;` or a line break throws `ExportFailed` with `reason === 'bad_sku'`.

## API (exact)
Both classes are in `src/Export/InvoiceExport.php`:

- `Shop\Export\InvoiceExport` (final): `to_csv(\Shop\Invoice\Invoice $invoice): string`.
- `Shop\Export\ExportFailed extends \RuntimeException` (final): `__construct(string $reason)`;
  public readonly `string $reason`.

## Tasks
| ID | Task | Files | Test-first | Depends on | Batch |
|----|------|-------|-----------|------------|-------|
| T1 | `InvoiceExport` and `ExportFailed` | src/Export/InvoiceExport.php | yes: tests/Export/InvoiceExportTest.php | — | A |
| T2 | Document the export | docs/invoices.md | no | T1 | B |

## Acceptance tests
- AT1: two lines → header, two rows and the total row. Auto (phpunit).
- AT2: no lines, and a SKU with `;` → `ExportFailed` with the right `reason`. Auto.

## Risks / open questions
- None open.
