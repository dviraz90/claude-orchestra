# Pricing

`Shop\Pricing\OrderTotal::calculate(Cart $cart)` returns a `TotalBreakdown`:

| Field | Meaning |
|---|---|
| `subtotalCents` | Sum of line items |
| `shippingCents` | 1500, or 0 when the subtotal is 0 or at least 20000 |
| `totalCents` | `subtotalCents + shippingCents` |

All amounts are integers in cents.
