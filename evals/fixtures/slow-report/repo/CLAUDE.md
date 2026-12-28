# Shop reports

Python 3.10+, standard library only. The data is in SQLite.

## Rules

1. Type hints on every function. Money is always an `int` in cents.
2. `shop/schema.sql` is the database's schema. Changing it needs a migration, so say so in the plan.
3. SQL values are always bound with `?`, never put into the text of the query.
4. Tests: `unittest`, under `tests/`. Run them with `python3 -m unittest discover -s tests`.
5. `shop.db` is a local copy with made-up data. `python3 tools/make_db.py` builds it again.
