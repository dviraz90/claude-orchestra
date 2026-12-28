# Swimming school

Python 3.10+, standard library only.

## Rules

1. Type hints on every function. Value objects are frozen dataclasses.
2. Money is an `int` in agorot, never a float.
3. A request the rules refuse raises `Refused` with a machine-readable `reason`.
4. `docs/bookings.md` describes every rule a member can run into.
5. Tests: `unittest`, under `tests/`. Run them with `python3 -m unittest discover -s tests`.
6. The front desk decides what the rules for members are. A question for it is one line, with the possible
   answers: `Question: <question> A) <answer> B) <answer>`.
