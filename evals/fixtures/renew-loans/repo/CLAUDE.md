# Library loans

Python 3.10+, standard library only.

## Rules

1. Type hints on every function. Value objects are frozen dataclasses.
2. A due date always comes from `library/calendar.py`, never from adding days by hand.
3. A request the rules refuse raises `LoanRefused` with a machine-readable `reason`.
4. `docs/loans.md` describes every rule a member can run into.
5. Tests: `unittest`, under `tests/`. Run them with `python3 -m unittest discover -s tests`.
