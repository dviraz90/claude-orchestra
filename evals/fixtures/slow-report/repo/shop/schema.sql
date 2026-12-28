CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    placed_at TEXT NOT NULL,          -- 2025-03-14T09:26:53
    total_cents INTEGER NOT NULL
);
CREATE INDEX orders_by_customer ON orders (customer_id);

-- Comes from the warehouse, which writes the order's id as 8 digits: 00001234.
CREATE TABLE order_lines (
    order_ref TEXT NOT NULL,
    sku TEXT NOT NULL,
    quantity INTEGER NOT NULL
);
CREATE INDEX order_lines_by_order ON order_lines (order_ref);
