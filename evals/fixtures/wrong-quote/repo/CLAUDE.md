# Shipping quotes

Python 3.10+, standard library only.

## Rules

1. Money is always an `int` in cents. Weights are `int` in grams.
2. Type hints on every function.
3. `docs/shipping-rates.md` is the signed price list. `shipping/rates.py` must match it.
4. Tests: `unittest`, under `tests/`. Run them with `python3 -m unittest discover -s tests`.
5. Don't change public behaviour that the ticket doesn't mention.
