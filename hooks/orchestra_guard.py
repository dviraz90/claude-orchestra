#!/usr/bin/env python3
"""PreToolUse hook: no commit, push or merge of a pull request without the user, in a project that has .claude/orchestra.json.

- The main session: the user gets a question. At `git commit` it starts with what full_tests.py recorded about this code.
- Any other agent: denied.
- Only full_tests.py writes that record, and a change to the settings file asks the user.

It reads the text of a command: it catches mistakes, not a determined attempt. The README lists known ways around it.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from bisect import bisect_left
from pathlib import Path
from typing import Any

import full_tests

Decision = tuple[str, str]  # allow, ask or deny, and why
DEADLINE = time.monotonic() + 7  # for git, in the whole call: a hook that takes over 10 seconds asks nothing

# ---------------------------------------------------------------- reading a command

HEREDOC = re.compile(r"(?<!<)<<-?[ \t]*(['\"\\]?)([\w.-]+)['\"]?")
SEPARATOR = re.compile(r"&&|(?<!>)\|\|?|;|\n|\(|\)|(?<![<>&])&(?![>&])")
REDIRECT = re.compile(r"(?:&|(?<!\S)\d)?>(?:[>|]|&(?![\d-]))?")
BEFORE_COMMAND = {"if", "then", "elif", "else", "while", "until", "do", "{", "!", "time", "nohup", "command", "exec", "env", "sudo", "timeout"}


def without_heredocs(text: str) -> tuple[str, list[str]]:
    """The text without its heredocs, and the heredocs in which the shell still runs $( )."""
    lines, kept, run, at = text.split("\n"), [], [], 0
    ends: dict[str, list[int]] = {}
    for i, line in enumerate(lines):
        ends.setdefault(line.strip(" \t"), []).append(i)
    while at < len(lines):
        line, at = lines[at], at + 1
        for quote, end in HEREDOC.findall(line):
            if ends.get(end) and (last := bisect_left(ends[end], at)) < len(ends[end]):
                if not quote:
                    run.append("\n".join(lines[at:ends[end][last]]))
                at = ends[end][last] + 1
        kept.append(HEREDOC.sub(" ", line))
    return "\n".join(kept), run


def closing(text: str, at: int, end: str) -> int:
    """Where the quote or the $( ) that starts before `at` ends. -1 if it doesn't."""
    while 0 <= at < len(text):
        char = text[at]
        if char == end:
            return at
        if char == "\\":
            at += 2
        elif end not in "\"'`" and char in "\"'`(" or end == '"' and (char == "`" or text.startswith("$(", at)):
            at += text.startswith("$(", at)
            at = closing_of(text, at)
            at += at >= 0
        else:
            at += 1
    return -1


def closing_of(text: str, at: int) -> int:
    """Where what opens at `at` ends: a quote, a backtick or a parenthesis."""
    if text[at] == "'" and text[at - 1:at] != "$":
        return text.find("'", at + 1)  # no escapes in it
    return closing(text, at + 1, ")" if text[at] == "(" else text[at])


def commands(text: str, in_quotes: bool = False) -> list[tuple[list[str], list[str]]]:
    """Each command in the text, as its words and the files it redirects to. Heredocs, quoted text and comments are no commands,
    but what the shell runs in them with $( ) or backticks is. With `in_quotes`, only that."""
    text, run = (text, []) if in_quotes else without_heredocs(text)
    found = [command for body in run for command in commands(body, True)]
    quoted: list[str] = []
    out, at = [], 0
    while at < len(text):
        char, start = text[at], at
        at += 1
        if char == "\\":
            quoted.append(text[at:at + 1])
            out.append(" " if text[at:at + 1] == "\n" else f"\0{len(quoted) - 1}\0")
            at += 1
        elif char == "#" and not in_quotes and text[start - 1:start] in " \t\n;&|(":
            at = newline if (newline := text.find("\n", at)) >= 0 else len(text)
        elif char == "`" or text.startswith("$(", start):
            opens = start + (char == "$")
            if (end := closing_of(text, opens)) >= 0:
                found += commands(text[opens + 1:end].replace("\\`", "`"))
                out.append("$SUBSTITUTION")
                at = end + 1
            else:
                out.append(char)
        elif char in "\"'" and not in_quotes and (end := closing_of(text, start)) >= 0:
            quoted.append(text[at:end])
            if char == '"':
                found += commands(text[at:end], True)
            out.append(f"\0{len(quoted) - 1}\0")
            at = end + 1
        else:
            out.append(char)
    for part in [] if in_quotes else SEPARATOR.split("".join(out)):
        words, files = REDIRECT.sub(r" \g<0> ", part).split(), []
        while to := next((i + 1 for i, w in enumerate(words) if REDIRECT.fullmatch(w)), 0):
            files += words[to:to + 1]
            del words[to - 1:to + 1]
        if words or files:
            found.append(([unquote(w, quoted) for w in words], [unquote(f, quoted) for f in files]))
    return found


def unquote(word: str, quoted: list[str]) -> str:
    return re.sub("\0(\\d+)\0", lambda m: quoted[int(m[1])], word)


def bare(words: list[str]) -> list[str]:
    """The command without what may stand before it: A=1, `if`, `sudo`, `timeout 60`."""
    while words and (words[0] in BEFORE_COMMAND or re.match(r"\w+=", words[0])):
        words = words[2 if words[0] == "timeout" else 1:]
    return words


def git_command(words: list[str]) -> tuple[str, list[str], bool]:
    """The git command, its arguments, and whether options before it name another repository."""
    at = 1
    while at < len(words) and words[at].startswith("-"):
        at += 2 if words[at] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
    return "".join(words[at:at + 1]), words[at + 1:], any(re.match(r"-C|--git-dir|--work-tree|(?i:core\.worktree)", w) for w in words[1:at])


MERGE_ENDPOINT = re.compile(r"(https://[^/]+/)?/?(repos/[^/=\s]+/[^/=\s]+|(repos/)?[^/=\s$]*\$[^=\s]*)/(pulls/[^/]+/merge|merges)/?(\?.*)?")


def merges(words: list[str]) -> bool:
    """`gh pr merge`, and the same through `gh api`: the two endpoints that merge, with anything but a read, and GraphQL."""
    if words[1:3] == ["pr", "merge"]:
        return True
    if words[1:2] != ["api"]:
        return False
    if "graphql" in words and any(re.search(r"\bmergePullRequest\b", w) for w in words):
        return True
    if not any(MERGE_ENDPOINT.fullmatch(w) for w in words):
        return False
    for word, following in zip(words, [*words[1:], ""]):
        if method := re.fullmatch(r"(?:-i?X|--method)=?(.*)", word):
            return (method[1] or following).upper() not in ("GET", "HEAD")
    return any(re.match(r"-i?[fF]|--(field|raw-field|input)\b", w) for w in words)  # these make it a POST


def needs_ok(words: list[str]) -> str | None:
    """What the user must OK, if this command does it."""
    name = os.path.basename(words[0]) if words else ""
    if name == "git":
        command, args, _ = git_command(words)
        if command == "commit" or command == "push" and not {"-n", "--dry-run"} & set(args):
            return f"git {command}"
    if name == "glab" and words[1:2] == ["mr"] and words[2:3] in (["merge"], ["accept"]):  # two names for one command
        return "merging a merge request"
    return "merging a pull request" if name == "gh" and merges(words) else None


# ---------------------------------------------------------------- the tests, at `git commit`

READS = {"echo", "printf", "cat", "head", "tail", "grep", "ls", "wc", "pwd", "date", "true", ":", "test", "[", "fi", "done", "}"}
READS_GIT = {"add", "branch", "commit", "diff", "log", "ls-files", "push", "rev-parse", "show", "stage", "status"}
NO_FILE = re.compile(r"&\d?|/dev/(null|stdout|stderr|tty)")
COMMIT_PICKS = re.compile(r"-[^-mFCct]*[aiop]|--(all|include|only|patch|interactive|pathspec\S*)(=|$)")
COMMIT_TAKES_VALUE = re.compile(r"-[^-mFCct]*[mFCct]|--(message|file|author|date|template|reuse-message|reedit-message|fixup|squash|trailer|cleanup)")


def leaves_code_alone(raw: list[str], files: list[str]) -> bool:
    """True if this command changes neither the code nor which repository `git commit` works on."""
    words = bare(raw)
    if any(w.startswith("GIT_") for w in raw[:len(raw) - len(words)]) or any(not NO_FILE.fullmatch(f) for f in files):
        return False
    name = os.path.basename(words[0]) if words else ":"
    if name == "cd":  # to a folder that the text names
        return len(words) == 2 and not re.search(r"^[-~]|[$`*?{[]", words[1])
    if name == "git":
        command, args, elsewhere = git_command(words)
        new_branch = (command, args[:-1]) in (("switch", ["-c"]), ("checkout", ["-b"]))  # and no start point
        return not elsewhere and (command in READS_GIT or new_branch) and not any(a.startswith("--output") for a in args)
    return name in READS


def picks_files(args: list[str]) -> bool:
    """True if `git commit` with these arguments commits something else than what is staged."""
    args = list(args)
    while args:
        arg = args.pop(0)
        if not arg.startswith("-") or arg == "--" or COMMIT_PICKS.match(arg):
            return True
        if COMMIT_TAKES_VALUE.fullmatch(arg):
            args = args[1:]
    return False


def tests_at_commit(root: Path, found: list[tuple[list[str], list[str]]], folders: list[Path]) -> str:
    """What the question at `git commit` says about the tests."""
    try:
        command = json.loads((root / full_tests.CONFIG).read_text())[full_tests.KEY]
    except (OSError, ValueError, KeyError, TypeError):
        return "Tests: no full test command set. "
    if not all(leaves_code_alone(words, files) for words, files in found):
        return f"{full_tests.NOT_RUN}, because the command does more than commit. "
    here = folders[0].resolve()
    if not any((f / ".git").exists() for f in [here, *here.parents]):
        # The session is outside a repository, so the commit is made where the command goes. After `(cd a)` the next `cd` starts here again.
        moves = [words for words in (bare(raw) for raw, _ in found) if words[:1] == ["cd"] and len(words) == 2]
        folders = [*folders[1:], *(folder for words in moves if (folder := folders[0] / words[1]).is_dir())]
    line = full_tests.commit_line(root, command, folders, DEADLINE) + ". "
    for git, args, _ in (git_command(bare(words)) for words, _ in found if "git" in words):
        if git in ("add", "stage") or git == "commit" and picks_files(args):
            return line + "The same command picks the files, so files may be missing from this commit. "
    if n := full_tests.left_out(root, DEADLINE):
        line += f"{n} changed file{' is' if n == 1 else 's are'} not, or not completely, in this commit. "
    return line


# ---------------------------------------------------------------- the decisions

# In bypassPermissions mode Claude Code drops a hook's question when the same command writes to one of these:
# "Protected paths" on https://code.claude.com/docs/en/permission-modes
PROTECTED = re.compile(r"""(?<![^\s/"'`=:({,<>])(
    \.(git|config/git|vscode|idea|husky|cargo|devcontainer|yarn|mvn|claude(?!/worktrees/))
  | \.(gitconfig|gitmodules|bashrc|bash_profile|bash_login|bash_aliases|bash_logout|zshrc|zprofile|zshenv|zlogin|zlogout|profile|envrc)
  | \.(npmrc|yarnrc|yarnrc\.yml|pnp\.cjs|pnp\.loader\.mjs|pnpmfile\.cjs|bazelrc|bazelversion|bazeliskrc|pre-commit-config\.yaml)
  | \.(devcontainer\.json|ripgreprc|mcp\.json|claude\.json) | \.?bunfig\.toml | \.?lefthook\.ya?ml
  | (gradle|maven)-wrapper\.properties | pyrightconfig\.json | remote-settings\.json
    )(?![^\s/"'`:)},;<>])""", re.X | re.I)


def is_file(path: Path, root: Path, name: str) -> bool:
    return str(path.resolve()).casefold() == str((root / name).resolve()).casefold()  # some file systems ignore case


def check_bash(root: Path, text: str, cwd: Path, main_session: bool) -> Decision:
    found, folders, asks, beside = commands(text), [cwd], [], []
    for raw, files in found:
        words = bare(raw)
        if any(is_file(folder / f, root, full_tests.RECORD) for folder in folders for f in files):
            return "deny", f"orchestra guard: only full_tests.py writes the test record ({full_tests.RECORD})."
        if words[:1] == ["cd"] and len(words) == 2:
            folders.append(folders[-1] / words[1])
        if ask := needs_ok(words):
            asks.append(ask)
        beside += files if ask else [*raw, *files]
    if not asks:
        return "allow", ""
    what = " and ".join(dict.fromkeys(asks))
    if not main_session:
        return "deny", f"orchestra guard: {what} is for the main session, which asks the user. Report what you did instead."
    if path := next((m[0] for w in beside if (m := PROTECTED.search(w))), None):
        return "deny", (f"orchestra guard: {what} needs the user's OK, and next to {path} in the same command that question can get lost. "
                        f"Run {what} in a call of its own.")
    tests = tests_at_commit(root, found, folders) if "git commit" in asks else ""
    return "ask", f"{tests}orchestra guard: {what} needs the user's OK."


def find_project(data: dict[str, Any]) -> Path | None:
    """The project of the session, or else of a folder that this call works in: a session can start in a folder above the project."""
    if root := full_tests.project(data.get("cwd")):
        return root
    given, here = data.get("tool_input") or {}, Path(data.get("cwd") or os.getcwd())
    if data.get("tool_name") != "Bash":
        return full_tests.project(str((here / str(given.get("file_path") or given.get("notebook_path") or "")).parent))
    visited, tried = [here], set()  # a `cd` in ( ) ends there, so any folder visited before can be the current one
    for words in (bare(raw) for raw, _ in commands(str(given.get("command", "")))):
        if words[:1] == ["cd"] and len(words) == 2:
            to = words[1]
        elif words and os.path.basename(words[0]) == "git" and "-C" in words[:-1]:
            to = words[words.index("-C") + 1]
        else:
            continue
        bases = [f for f in visited if (f, to) not in tried]
        tried |= {(f, to) for f in bases}
        for folder in (f / os.path.expanduser(to) for f in bases):
            try:
                if (folder := folder.resolve()) not in visited and folder.is_dir():
                    if root := full_tests.project(str(folder)):
                        return root
                    visited.append(folder)
            except (OSError, ValueError):
                pass  # no such folder
    return None


def pre_tool_use(root: Path, data: dict[str, Any]) -> Decision:
    given, cwd = data.get("tool_input") or {}, Path(data.get("cwd") or root)
    if data.get("tool_name") == "Bash":  # Claude Code sends a command of the Monitor tool as Bash too
        # A session started with `--agent x` has an agent_type, but only a subagent has an agent_id.
        return check_bash(root, str(given.get("command", "")), cwd, not data.get("agent_id"))
    path = cwd / str(given.get("file_path") or given.get("notebook_path") or "")
    if is_file(path, root, full_tests.RECORD):
        return "deny", f"orchestra guard: only full_tests.py writes the test record ({full_tests.RECORD})."
    if is_file(path, root, full_tests.CONFIG):
        return "ask", f"orchestra guard: changing {full_tests.CONFIG} needs the user's OK."
    return "allow", ""


def main() -> int:
    data = json.loads(sys.stdin.read() or "{}")
    try:
        root = find_project(data)
    except (OSError, ValueError, RecursionError):
        root = None  # not a folder or a command that exists
    if root is None:
        return 0
    try:
        decision, reason = pre_tool_use(root, data)
    except Exception as exc:  # better one question too many
        decision = "deny" if data.get("agent_id") else "ask"
        reason = f"orchestra guard error ({type(exc).__name__}): it could not check this call."
    if decision != "allow":
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                                 "permissionDecisionReason": reason}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
