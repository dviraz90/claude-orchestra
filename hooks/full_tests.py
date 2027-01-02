#!/usr/bin/env python3
"""Runs the project's full test command and records the result, so that no agent has to be believed.

    python3 full_tests.py      from the project; the command is `full_test_command` in .claude/orchestra.json

The record holds a hash of the code that was tested. The guard reads it at `git commit`, and denies
other writes to it. The change itself goes to a file for the reviewer, from the same snapshot.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

CONFIG = ".claude/orchestra.json"
KEY = "full_test_command"
RECORD = ".claude/orchestra/tests.json"
LOG = ".claude/orchestra/tests.log"
DIFF = ".claude/orchestra/review.diff"
MAIN_BRANCHES = ["origin/HEAD", "origin/main", "origin/master", "main", "master"]
NOT_CODE = [".claude/orchestra", ".claude/plans"]  # run state and plans may change after the tests
NOT_RUN = "Tests: not run on this code"
TAIL_LINES = 20
FAILED = re.compile(r"\b(\d+) (?:failed|errors?)\b|\b(?:failures|errors)[:=] ?(\d+)", re.IGNORECASE)


def git(root: Path, *args: str, deadline: float | None = None, env: dict[str, str] | None = None) -> str:
    left = None if deadline is None else max(0.1, deadline - time.monotonic())
    return subprocess.run(["git", *args], cwd=root, env={**os.environ, **(env or {})}, timeout=left,
                          check=True, capture_output=True, text=True, errors="surrogateescape").stdout


def first_own_commit(root: Path, branch: str) -> str | None:
    """The oldest commit of this branch that was made in this clone, from git's log of the branch. None if there is none."""
    for line in reversed(git(root, "reflog", "show", "--format=%H %gs", f"refs/heads/{branch}").splitlines()):
        commit, _, action = line.partition(" ")
        made: list[str] = []
        if action.startswith(("commit", "cherry-pick", "revert", "am:")):
            made = [commit]
        elif " (finish): " in action:  # it ends with the commit that the branch was rebased onto
            made = git(root, "rev-list", "--reverse", f"{action.split()[-1]}..{commit}").split()
        for own in made:
            try:
                git(root, "merge-base", "--is-ancestor", own, "HEAD")
                return own
            except subprocess.CalledProcessError:
                pass  # amended or rebased since
    return None


def nearest_branch_point(root: Path) -> str | None:
    """The last commit that this branch shares with another branch on origin. None on a main branch, or if there is no such commit.

    Asks for all branches at once: `git merge-base` for each of hundreds of branches takes too long."""
    this = git(root, "branch", "--show-current").strip()
    if this in ("", "main", "master"):
        return None
    pushed = f"refs/remotes/origin/{this}"
    remote = git(root, "for-each-ref", "--format=%(refname)", "refs/remotes/origin").split()
    # A branch with a commit of this one was built on it, or this one was merged into it. The history can't tell that from the branch
    # that this one was made from, so ask which commit was the first here.
    if own := first_own_commit(root, this) or (pushed if pushed in remote else None):
        remote = git(root, "for-each-ref", "--format=%(refname)", f"--no-contains={own}", "refs/remotes/origin").split()
    others = [branch for branch in remote if branch != pushed]
    if not others:
        return None
    commits = git(root, "rev-list", "--boundary", "HEAD", "--not", *others).split()
    if not commits:  # this branch has no commits of its own yet
        return git(root, "rev-parse", "HEAD").strip()
    points = [commit[1:] for commit in commits if commit.startswith("-")]
    return min(points, key=lambda point: int(git(root, "rev-list", "--count", f"{point}..HEAD")), default=None)


def diff_base(root: Path) -> tuple[str, bool]:
    """The commit where this branch left the branch it was made from, and True. The last commit and False if git can't tell."""
    try:
        if point := nearest_branch_point(root):
            return point, True
    except subprocess.CalledProcessError:  # for example no commit yet
        pass
    for branch in MAIN_BRANCHES:
        try:
            return git(root, "merge-base", "HEAD", branch).strip(), True
        except subprocess.CalledProcessError:
            pass
    try:
        return git(root, "rev-parse", "--verify", "HEAD").strip(), False
    except subprocess.CalledProcessError:  # no commit yet: everything is new
        return git(root, "hash-object", "-t", "tree", os.devnull).strip(), True


def keep_out_of_commits(root: Path) -> None:
    """Has git ignore the folder with the record, in this clone only."""
    folder = os.path.dirname(RECORD)
    try:
        exclude = root / git(root, "rev-parse", "--git-path", "info/exclude").strip()
        ignored = subprocess.run(["git", "check-ignore", "--no-index", RECORD, LOG, DIFF], cwd=root, capture_output=True)
        if ignored.returncode < 2 and len(ignored.stdout.splitlines()) < 3:
            exclude.parent.mkdir(exist_ok=True)
            text = exclude.read_text() if exclude.exists() else ""
            exclude.write_text(text + ("\n" if text and not text.endswith("\n") else "") + f"**/{folder}/\n")
    except (OSError, ValueError, subprocess.SubprocessError):
        pass  # no git repository


def tree_hash(root: Path, deadline: float | None = None, diff_from: str | None = None) -> str | None:
    """Hash of the repository's files as they are now, also untracked ones, but not ignored ones.

    Works on a copy of the index, so nothing is staged or stored. None if git can't tell in time.
    With `diff_from`, a commit, it also writes what changed since then to DIFF."""
    try:
        index, objects = (root / p for p in git(root, "rev-parse", "--git-path", "index", "--git-path", "objects",
                                                deadline=deadline).splitlines())
        with tempfile.TemporaryDirectory() as tmp:
            if index.exists():
                shutil.copy2(index, Path(tmp) / "index")  # with its time, which git compares with the files'
            (Path(tmp) / "objects").mkdir()
            env = {"GIT_INDEX_FILE": f"{tmp}/index", "GIT_OBJECT_DIRECTORY": f"{tmp}/objects",
                   "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(objects.resolve())}
            git(root, "add", "-A", "--", ":/", deadline=deadline, env=env)
            git(root, "rm", "-r", "-f", "-q", "--cached", "--ignore-unmatch", "--", *NOT_CODE, deadline=deadline, env=env)
            tree = git(root, "write-tree", deadline=deadline, env=env).strip()
            if diff_from:
                # diff-tree, because `git diff` follows the user's settings, and a textconv filter can hide a change or decrypt a file
                git(root, "diff-tree", "-r", "-p", "-M", "--no-ext-diff", "--no-textconv", "--no-relative",
                    f"--output={root / DIFF}", diff_from, tree, "--", ":/", *(f":(exclude){p}" for p in NOT_CODE), env=env)
            return tree
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def failed_tests(output: str) -> int | None:
    """How many tests failed, from the last line that says so."""
    for line in reversed(output.splitlines()):
        if not line.startswith("Snapshots:") and (found := FAILED.findall(line)):  # Jest's last line
            return sum(int(a or b) for a, b in found) or None
    return None


def result_line(record: dict[str, Any]) -> str:
    if record["exit_code"] == 0:
        return "Tests: green on exactly this code"
    failed = record.get("failed")
    return "Tests: RED, " + (f"{failed} failed" if failed else f"exit code {record['exit_code']}")


def commit_line(root: Path, command: Any, folders: list[Path], deadline: float) -> str:
    """What the record says about the code that `git commit` in one of these folders would commit."""
    try:
        record = json.loads((root / RECORD).read_text())
        repos = {git(f, "rev-parse", "--show-toplevel", deadline=deadline) for f in [root, *folders]}
        if record["command"] == command and len(repos) == 1 and record["tree"] == tree_hash(root, deadline):
            return f"{result_line(record)} (`{command}`)"
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        pass
    return NOT_RUN


def left_out(root: Path, deadline: float) -> int:
    """How many changed or new files are not staged, or not completely."""
    try:
        status = git(root, "status", "--porcelain=v1", "-z", "-uall", "--no-renames", "--", ":/",
                     *(f":(exclude){p}" for p in NOT_CODE), deadline=deadline)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0
    return sum(entry[1] != " " for entry in status.split("\0") if entry)


def project(folder: str | None = None) -> Path | None:
    """The project's folder: the nearest one with the settings file, from where the session started up, or else from this folder up."""
    starts = [Path(f).resolve() for f in (os.environ.get("CLAUDE_PROJECT_DIR"), folder or os.getcwd()) if f]
    return next((p for start in starts for p in [start, *start.parents] if (p / CONFIG).is_file()), None)


def main() -> int:
    root = project() or Path.cwd()
    try:
        command = json.loads((root / CONFIG).read_text())[KEY]
    except (OSError, ValueError, KeyError, TypeError):
        command = None
    if not isinstance(command, str) or not command.strip():
        print(f'No full test command. Ask the user for it and save it in {CONFIG}: {{"{KEY}": "..."}}')
        return 2
    record, log, diff = root / RECORD, root / LOG, root / DIFF
    record.parent.mkdir(parents=True, exist_ok=True)
    for old in (record, diff):
        old.unlink(missing_ok=True)  # a run that is cut off leaves no record
    keep_out_of_commits(root)
    started = time.time()
    try:
        base, complete = diff_base(root)
    except (OSError, ValueError, subprocess.SubprocessError):
        base, complete = None, True  # no git repository
    tree = tree_hash(root, diff_from=base)
    with open(log, "wb") as out:  # pipefail: `tests | tail` is red when the tests are
        code = subprocess.run(["bash", "-o", "pipefail", "-c", command], cwd=root, stdin=subprocess.DEVNULL,
                              stdout=out, stderr=subprocess.STDOUT).returncode
    output = log.read_text(errors="replace")
    result = {"command": command, "exit_code": code, "failed": failed_tests(output) if code else None, "tree": tree,
              "counts": tree is not None and tree == tree_hash(root),  # False if files changed during the run
              "tail": [line[:300] for line in output.splitlines()[-TAIL_LINES:]],
              "at": time.strftime("%FT%TZ", time.gmtime(started)), "seconds": round(time.time() - started, 1)}
    if tree is not None:
        record.write_text(json.dumps(result, indent=1) + "\n")
    print("\n".join(result["tail"]))
    print(f"\n{result_line(result)} (`{command}`, {result['seconds']} s, all output in {LOG})")
    if base and diff.exists():
        title = git(root, "log", "-1", "--no-show-signature", "--format=%h %s", base).strip() or "none, all files are new"
        print(f"The change for the reviewer: {DIFF}. It starts after this commit: {title}")
        if not complete:
            print("git can't tell where this branch left the main branch, so commits made before are NOT in that file.")
    if tree is None:
        print("Not recorded: git could not read the project's files.")
    elif not result["counts"]:
        print("Files changed during the run, so this result doesn't count for the code as it is now. "
              "If the tests write files, git should ignore them.")
    return code


if __name__ == "__main__":
    sys.exit(main())
