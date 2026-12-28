# Vegetable boxes

Python 3.10+, standard library only.

## Rules

1. Type hints on every function. Value objects are frozen dataclasses.
2. Money is an `int` in agorot, never a float.
3. A week is written as the date of its Monday.
4. `docs/customers.md` describes what we promise customers.
5. Tests: `unittest`, under `tests/`. Run them with `python3 -m unittest discover -s tests`.
6. An answer to a decision ticket ends with one line for each thing that would go wrong, also when only one of the
   designs causes it: `Risk: <file>: <what goes wrong, and with which design>`.
