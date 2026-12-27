from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path

from shop.report import Month, customer_report

SCHEMA = Path(__file__).resolve().parent.parent / "shop" / "schema.sql"


class ReportTest(unittest.TestCase):
    def test_months_of_one_customer_and_year(self) -> None:
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(SCHEMA.read_text())
        db.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)", [
            (1, 7, "2025-02-01T10:00:00", 1000), (10, 7, "2025-02-20T10:00:00", 500), (3, 7, "2025-01-05T10:00:00", 700),
            (4, 7, "2024-02-01T10:00:00", 900), (5, 8, "2025-02-01T10:00:00", 800)])
        db.executemany("INSERT INTO order_lines VALUES (?, 'A', ?)", [
            ("00000001", 2), ("00000001", 1), ("00000010", 4), ("00000003", 1), ("00000004", 1), ("00000005", 1)])
        self.assertEqual(customer_report(db, 7, 2025), [Month("2025-01", 1, 1, 700), Month("2025-02", 2, 7, 1500)])
