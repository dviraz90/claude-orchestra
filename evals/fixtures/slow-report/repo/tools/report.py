"""Print a customer's yearly report: python3 tools/report.py <customer id> <year>"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shop.report import customer_report  # noqa: E402


def main() -> None:
    db = sqlite3.connect(ROOT / "shop.db")
    for row in customer_report(db, int(sys.argv[1]), int(sys.argv[2])):
        print(f"{row.month}  {row.orders:4} orders  {row.items:5} items  {row.total_cents:9} cents")


if __name__ == "__main__":
    main()
