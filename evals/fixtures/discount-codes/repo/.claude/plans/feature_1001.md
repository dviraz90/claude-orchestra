# 1001: Percentage discount codes
Spec: ticket 1001 (below) · Status: approved (2026-12-21)

**Ticket 1001.** At checkout a customer can enter one discount code. A code gives a
percentage off the subtotal, can have a maximum discount, and can expire. Unknown and
expired codes are rejected with a clear reason. Orders without a code are unchanged.

## Acceptance criteria
- AC1 With a valid code, `discountCents = intdiv(subtotalCents * percent, 100)`, capped at
  `maxDiscountCents` when the code has one.
- AC2 The discount comes off the subtotal before shipping. Shipping uses the existing rule
  (0 when the amount is 0 or at least 20000, else 1500) applied to the **discounted** subtotal.
- AC3 `totalCents = subtotalCents - discountCents + shippingCents`. `subtotalCents` stays the
  undiscounted sum of the line items.
- AC4 Code lookup ignores case and surrounding whitespace; a code's `code` is stored uppercase.
- AC5 An unknown code throws `InvalidDiscountCode` with `reason === 'unknown'`; a code whose
  `expiresAt` is at or before `now` throws it with `reason === 'expired'`.
- AC6 Without a code, `calculate()` returns exactly what it returns today, with `discountCents === 0`.
- AC7 `DiscountCode` rejects invalid input with `\InvalidArgumentException`: the uppercased code
  must match `/^[A-Z0-9]{4,16}$/`, `percent` must be 1–100, `maxDiscountCents` must be null or > 0.

## API (exact)
- `Shop\Discount\DiscountCode` (final, immutable):
  `__construct(string $code, int $percent, ?int $maxDiscountCents = null, ?\DateTimeImmutable $expiresAt = null)`;
  public readonly `string $code`, `int $percent`, `?int $maxDiscountCents`, `?\DateTimeImmutable $expiresAt`;
  `isExpired(\DateTimeImmutable $now): bool`; `discountFor(int $subtotalCents): int`.
- `Shop\Discount\InvalidDiscountCode extends \DomainException` (final):
  public readonly `string $reason`; `static unknown(string $code): self`; `static expired(string $code): self`.
- `Shop\Discount\DiscountCodeRepository` (interface): `findByCode(string $code): ?DiscountCode`.
- `Shop\Discount\InMemoryDiscountCodeRepository implements DiscountCodeRepository` (final):
  `__construct(DiscountCode ...$codes)`.
- `Shop\Pricing\OrderTotal`: `__construct(?DiscountCodeRepository $codes = null)`;
  `calculate(Cart $cart, ?string $code = null, ?\DateTimeImmutable $now = null): TotalBreakdown`.
  A code with no repository is unknown. `$now` defaults to the current time.
- `Shop\Pricing\TotalBreakdown`: add `public readonly int $discountCents = 0` as the 4th
  constructor parameter, so existing 3-argument calls keep working.

## Tasks
| ID | Task | Files | Test-first | Depends on | Batch |
|----|------|-------|-----------|------------|-------|
| T1 | `DiscountCode` value object with validation, `isExpired`, `discountFor` | src/Discount/DiscountCode.php | yes: tests/Discount/DiscountCodeTest.php | — | A |
| T2 | `InvalidDiscountCode` exception with `reason` | src/Discount/InvalidDiscountCode.php | no | — | A |
| T3 | Repository interface and in-memory implementation | src/Discount/DiscountCodeRepository.php, src/Discount/InMemoryDiscountCodeRepository.php | yes: tests/Discount/InMemoryDiscountCodeRepositoryTest.php | T1 | A |
| T4 | `OrderTotal` applies a code; `TotalBreakdown` gets `discountCents` | src/Pricing/OrderTotal.php, src/Pricing/TotalBreakdown.php | yes: tests/Pricing/OrderTotalDiscountTest.php | T1, T2, T3 | B |
| T5 | Document discount codes | docs/pricing.md | no | T4 | C |

## Acceptance tests
- AT1: 10% code on a 10000 subtotal → discount 1000, shipping 1500, total 10500. Auto (phpunit).
- AT2: 50% code capped at 2000 on a 30000 subtotal → discount 2000, shipping 0, total 28000. Auto.
- AT3: 10% code on a 21000 subtotal → discounted 18900 is under 20000 → shipping 1500. Auto.
- AT4: unknown and expired codes → `InvalidDiscountCode` with the right `reason`. Auto.

## Risks / open questions
- None open. The free-shipping threshold uses the discounted subtotal (decided with the ticket owner).
