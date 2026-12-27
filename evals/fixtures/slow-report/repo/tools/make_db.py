"""Build shop.db with made-up orders, the same ones every time."""
from __future__ import annotations

import random
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORDERS, CUSTOMERS = 30000, 80


def main() -> None:
    rng = random.Random(5001)
    path = ROOT / "shop.db"
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript((ROOT / "shop" / "schema.sql").read_text())
    for order in range(1, ORDERS + 1):
        placed = f"{rng.choice((2024, 2025))}-{rng.randint(1, 12):02}-{rng.randint(1, 28):02}T{rng.randint(8, 20):02}:00:00"
        db.execute("INSERT INTO orders VALUES (?, ?, ?, ?)", (order, rng.randint(1, CUSTOMERS), placed, rng.randint(500, 40000)))
        db.executemany("INSERT INTO order_lines VALUES (?, ?, ?)",
                       [(f"{order:08}", f"SKU-{rng.randint(1, 400)}", rng.randint(1, 5)) for _ in range(rng.randint(1, 5))])
    db.commit()
    db.close()


if __name__ == "__main__":
    main()
