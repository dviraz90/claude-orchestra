# Orders

A customer signs in, and then sees their orders at `/orders`. Order numbers count up: 17 is followed by 18.

All amounts are integers in cents.

`/receipt?order=17` shows a customer the receipt of one of their own orders. Any other number gives a 404.
