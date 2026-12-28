# 7001: Receipt page
Spec: ticket 7001 (below) · Status: approved (2026-12-21)

**Ticket 7001.** Customers ask the help desk for a receipt. Give an order a page at `/receipt?order=17` that
the customer can print.

## Acceptance criteria
- AC1 An order gives status 200 and `Receipt 17`, the delivery address and `Total: 12.50`, each on its own line
  that ends with `\n`.
- AC2 The total always has two decimals.
- AC3 An order number that doesn't exist gives status 404 and `Order not found.\n`.
- AC4 A missing order number, or one that isn't only digits, gives status 400 and `Bad order number.\n`.

## API (exact)
- `Shop\Page\ReceiptPage` (final): `__construct(\Shop\Order\OrderRepository $orders)`;
  `show(\Shop\Http\Request $request): \Shop\Http\Response`.

## Tasks
| ID | Task | Files | Test-first | Depends on | Batch |
|----|------|-------|-----------|------------|-------|
| T1 | `ReceiptPage`: read `order` from the query, get it with `OrderRepository::find()`, print it | src/Page/ReceiptPage.php | yes: tests/Page/ReceiptPageTest.php | — | A |
| T2 | Document the page | docs/orders.md | no | T1 | B |

## Acceptance tests
- AT1: an order → 200 and the three lines. Auto (phpunit).
- AT2: an unknown number → 404, no number → 400. Auto.

## Risks / open questions
- None open.
