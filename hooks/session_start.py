#!/usr/bin/env python3
"""SessionStart hook: tells the session the rules, in a project that has .claude/orchestra.json.

Claude Code runs it at every start: a new session, a resume, a compaction and /clear.
"""
from __future__ import annotations

import json
from pathlib import Path

import full_tests

RULES = """orchestra is on in this project.
- Before you start a ticket, run `git fetch origin` and say if the branch it came from has moved on. Don't merge or rebase without asking.
- Before you change code for a ticket, write a short plan in .claude/plans/ and wait for the user's approval.
- Before a commit, run all tests: python3 "{script}". Run it again after the last change.
- That also writes {diff}, the change it tested. If it touches data or a schema, permissions, money,
  personal data or the public interface of a shared package, have orchestra:reviewer check that file before the commit.
- Never commit, push or merge a pull request without the user's OK. To ask for the commit, say what you did, what was not
  checked, and then run `git commit` in a call of its own: the question the user gets is that OK."""

OLD_KEYS = "- Tell the user once: these keys in {config} do nothing since orchestra 3.0: {keys}."


def main() -> None:
    root = full_tests.project()
    if root is None:
        return
    print(RULES.format(script=Path(full_tests.__file__).resolve(), diff=full_tests.DIFF))
    try:
        old = [key for key in json.loads((root / full_tests.CONFIG).read_text()) if key != full_tests.KEY]
    except (OSError, ValueError, TypeError):
        return
    if old:
        print(OLD_KEYS.format(config=full_tests.CONFIG, keys=", ".join(old)))


if __name__ == "__main__":
    main()
