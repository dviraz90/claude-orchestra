# Pricing

`Shop\Pricing\OrderTotal::calculate(Cart $cart)` returns a `TotalBreakdown`:

| Field | Meaning |
|---|---|
| `subtotalCents` | Sum of line items |
| `shippingCents` | 1500, or 0 when the subtotal is 0 or at least 20000 |
| `totalCents` | `subtotalCents + shippingCents` |

All amounts are integers in cents.

## Discount codes

`calculate(Cart $cart, ?string $code = null, ?\DateTimeImmutable $now = null)` takes one optional
code. `OrderTotal` looks it up in the `DiscountCodeRepository` passed to its constructor.

- `discountCents = intdiv(subtotalCents * percent, 100)`, capped at the code's `maxDiscountCents`.
- Shipping is decided on the discounted subtotal.
- `totalCents = subtotalCents - discountCents + shippingCents`.
- Unknown or expired codes throw `InvalidDiscountCode` with `reason` `unknown` or `expired`.
