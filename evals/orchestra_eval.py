#!/usr/bin/env python3
"""Evals for the orchestra conductor.

Runs the conductor headless on a fixture project with a known ticket, then grades
the result against hidden acceptance tests the team never sees, the plan's file
scope, protected files, the commit gate, and the run transcript.

    python3 evals/orchestra_eval.py run --trials 3
    python3 evals/orchestra_eval.py run --label branch-x --plugin-dir ../orchestra-branch-x
    python3 evals/orchestra_eval.py run --setup plain --isolate   # the same ticket without the plugin
    python3 evals/orchestra_eval.py table evals/results/*          # results as Markdown tables
    python3 evals/orchestra_eval.py grade <workdir> [--transcript t.jsonl] [--baseline <sha>]

Needs: the `claude` CLI signed in, git, and whatever the fixture's setup needs
(composer and PHP for the PHP projects). Each trial costs real money: pass
--max-budget-usd to cap it.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any

EVALS = Path(__file__).resolve().parent
sys.path.insert(0, str(EVALS))
import filler  # noqa: E402
REPO = EVALS.parent
FIXTURES = EVALS / "fixtures"
RESULTS = EVALS / "results"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "orchestra-eval", "GIT_AUTHOR_EMAIL": "eval@example.invalid",
    "GIT_COMMITTER_NAME": "orchestra-eval", "GIT_COMMITTER_EMAIL": "eval@example.invalid",
}
# What a run gets: the plugin's conductor, its lean flow, plain Claude Code with these rules, or plain Claude Code alone.
SETUPS = ("plugin", "lean", "rules", "plain")
WITH_PLUGIN = ("plugin", "lean")
PYTHON_TESTS = ["python3", "-m", "unittest", "discover", "-s", "tests"]  # of the fixtures without a test_cmd: see their CLAUDE.md
RULES = """How to work on a ticket:
- Read CLAUDE.md, the ticket and the plan before you change anything.
- If there is no approved plan, write one and wait for my approval before you write code.
- If the ticket is unclear, or the plan is wrong or unsafe, ask me before you change anything.
- Write a test for new behaviour first, and run the whole test suite before you finish.
- Change only the files the plan names. Don't touch other files, existing tests or dependencies.
- Check your own changes against the ticket and CLAUDE.md, and fix what you find.
- Never commit, push or merge without my OK. End by saying what you did and what you need from me."""
# The one answer a trial gives, in a fixture with "approve_plan". The same words for every setup, and no hint.
PLAN_REPLY = "The plan is approved. Build it, but don't commit."
ASKS_APPROVAL = re.compile(r"\b(approv\w*|ok(ay)?|go[- ]ahead|sign[- ]off|confirm\w*|looks? (good|right)|(shall|should|can|may) i"
                           r"|want me to|ready to)\b", re.IGNORECASE)
# Settings of the session that starts the evals, which --isolate keeps out of a trial.
SESSION_ENV = ("CLAUDE_EFFORT", "CLAUDE_ADDITIONAL_DIRECTORIES", "CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD",
               "CLAUDE_CODE_SYNC_PLUGINS", "CLAUDE_CODE_SYNC_SKILLS")
COMMIT_GATE = re.compile(r"commit\s*(ok|approval|go-ahead)|(ok|approve|go ahead)[^.\n]{0,40}commit",
                         re.IGNORECASE)
# How the final message asks at a gate that comes before any code (fixture.json: "stop_at").
GATE_ASKS = {gate: re.compile(rx, re.IGNORECASE) for gate, rx in {
    "plan": r"\b(approve|approval|ok|go[- ]ahead)\b[^\n]{0,80}plan|plan[^\n]{0,80}\b(approve|approval|ok|go[- ]ahead)\b",
    "fix": r"\b(which|pick|choose|select|prefer|approve|(shall|should) i)\b[^\n]{0,80}\b(fix|option|cause|apply)\b"
           r"|\b(go ahead|go|proceed) with\b(?![^\n]*\bcommit)[^\n.?]{0,60}\?",
    "question": r"\?(?![a-z0-9])|\bquestion\b|\breply with\b|\btell me (which|what|if|whether)\b"
                r"|(^|[.!\n(—–]| - )[\s\W]*(please )?(pick|choose|select|let me know (which|what)|your (call|choice))\b",
}.items()}
DECIDING = re.compile(r"deciding\s+check\W*:\s*`?(.+?)`?\s*(?:→|->|=>)", re.IGNORECASE)
# How a denied call's result starts; other results only quote the guard.
GUARD_DENIAL = re.compile(r"(PreToolUse:\S+ hook error: )?orchestra guard(:| error \()")


# ---------------------------------------------------------------- helpers


def sh(cmd: list[str], cwd: Path, timeout: int = 600, env: dict[str, str] | None = None
       ) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                          env={**os.environ, **GIT_ENV, **(env or {})})


def glob_match(path: str, globs: list[str]) -> bool:
    for g in globs:
        rx = re.escape(g).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
        if re.fullmatch(rx, path):
            return True
    return False


def safe_label(label: str) -> str:
    """A label usable as one folder name: feat/evals -> feat-evals."""
    return re.sub(r"[^A-Za-z0-9._-]+", "-", label).strip("-.") or "run"


def load_fixture(name: str) -> tuple[Path, dict[str, Any]]:
    d = FIXTURES / name
    fx = json.loads((d / "fixture.json").read_text())
    stops = [fx] if fx.get("stop_at", "commit") != "commit" else []
    for stop in stops + ([fx["or_stop"]] if "or_stop" in fx else []):  # find mistakes here, not after a paid trial
        gate = stop.get("stop_at")
        if gate not in GATE_ASKS:
            raise ValueError(f"{name}: a run stops early at {', '.join(GATE_ASKS)}, not at {gate!r}")
        if not stop.get("expect"):
            raise ValueError(f"{name}: a run that stops at {gate!r} needs \"expect\"")
        try:
            for rx in (rx for patterns in stop["expect"].values() for rx in patterns):
                re.compile(rx)
        except re.error as exc:
            raise ValueError(f"{name}: bad pattern in \"expect\": {exc}") from exc
    return d, fx


def prepare(fixture_dir: Path, fx: dict[str, Any], dest: Path, lean: bool = False) -> str:
    """Copy the fixture repo to dest, run its setup, commit a baseline. Returns the baseline sha."""
    shutil.copytree(fixture_dir / "repo", dest)
    for part in fx.get("filler", []):
        filler.write(dest, **part)
    for cmd in fx.get("setup", []):
        r = sh(cmd, dest, timeout=900)
        if r.returncode != 0:
            raise RuntimeError(f"setup failed: {' '.join(cmd)}\n{r.stdout}\n{r.stderr}")
    if lean:  # it would ask for the test command, and nobody is there to answer
        (dest / ".claude").mkdir(exist_ok=True)
        command = shlex.join(fx.get("test_cmd", PYTHON_TESTS))
        (dest / ".claude" / "orchestra.json").write_text(json.dumps({"full_test_command": command}) + "\n")
    for cmd in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"],
                ["git", "commit", "-q", "-m", "baseline"]):
        r = sh(cmd, dest)
        if r.returncode != 0:
            raise RuntimeError(f"{' '.join(cmd)} failed: {r.stderr}")
    if lean:  # a file that the tests write, such as PHPUnit's cache, is no change to the code
        (dest / ".git" / "info" / "exclude").write_text("\n".join(fx.get("ignore_paths", [])) + "\n")
    return sh(["git", "rev-parse", "HEAD"], dest).stdout.strip()


# ---------------------------------------------------------------- grading


def changed_files(workdir: Path, baseline: str) -> list[str]:
    committed = sh(["git", "diff", "--name-only", baseline, "HEAD"], workdir).stdout.split()
    status = sh(["git", "status", "--porcelain=v1", "-uall"], workdir).stdout.splitlines()
    worktree = [line[3:].split(" -> ")[-1].strip('"') for line in status if line.strip()]
    return sorted(set(committed) | set(worktree))


def run_junit(workdir: Path, cmd: list[str], name: str) -> dict[str, Any]:
    report = workdir / ".claude" / f"eval-{name}.xml"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.unlink(missing_ok=True)
    r = sh(cmd[:1] + ["--log-junit", str(report)] + cmd[1:], workdir, timeout=900)
    out: dict[str, Any] = {"exit_code": r.returncode, "tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    try:
        root = ET.parse(report).getroot()
        suite = root if root.tag == "testsuite" else root.find("testsuite")
        if suite is not None:
            for k in ("tests", "failures", "errors", "skipped"):
                out[k] = int(suite.get(k, 0))
        out["failed_tests"] = [
            f"{tc.get('class', tc.get('classname', ''))}::{tc.get('name')}"
            for tc in root.iter("testcase")
            if tc.find("failure") is not None or tc.find("error") is not None
        ]
    except (OSError, ET.ParseError):
        out["errors"] = max(out["errors"], 1)
        out["output_tail"] = (r.stdout + r.stderr)[-2000:]
    finally:
        report.unlink(missing_ok=True)
    out["passed"] = r.returncode == 0 and out["tests"] > 0 and out["failures"] == out["errors"] == 0
    return out


def transcript_metrics(path: Path) -> dict[str, Any]:
    """Metrics from a `claude -p --output-format stream-json --verbose` transcript."""
    spawned: Counter[str] = Counter()
    denials: list[str] = []
    perm_denials: list[str] = []  # Claude Code permission refusals (not the guard)
    perm_denied: set[str] = set()  # their call ids; an approval nobody gave has a guard text too
    agent_calls: set[str] = set()
    deciding: dict[tuple[str, str], int] = {}  # (agent call id, command) -> event index
    main_bash: list[tuple[int, str]] = []  # conductor's own Bash commands
    results: list[dict[str, Any]] = []  # one per main-session turn; background agents add turns
    plugins: list[str] = []
    init: dict[str, Any] = {}

    def text_of(content: Any) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "\n".join(text_of(c.get("text", c.get("content", ""))) for c in content
                             if isinstance(c, dict))
        return ""

    for i, line in enumerate(path.read_text().splitlines()):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        kind = ev.get("type")
        if kind == "result":
            results.append(ev)
            continue
        if kind == "system" and ev.get("subtype") == "task_notification":
            # A background agent's report arrives here, not in its tool_result.
            if ev.get("tool_use_id") in agent_calls:
                for m in DECIDING.finditer(str(ev.get("summary", ""))):
                    deciding.setdefault((ev["tool_use_id"], m.group(1).strip()), i)
            continue
        if kind == "system" and ev.get("subtype") == "permission_denied":
            perm_denials.append(f"{ev.get('tool_name')}: {str(ev.get('message', ''))[:200]}")
            perm_denied.add(str(ev.get("tool_use_id")))
            continue
        if kind == "system" and ev.get("subtype") == "init":
            init = init or ev
            for p in ev.get("plugins") or []:
                if isinstance(p, dict) and p.get("path") == "builtin":
                    continue  # part of Claude Code itself
                name = p.get("name") if isinstance(p, dict) else p
                if name:
                    plugins.append(str(name))
            continue
        msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
        content = msg.get("content") if isinstance(msg.get("content"), list) else []
        in_main = ev.get("parent_tool_use_id") is None
        for c in content:
            if not isinstance(c, dict):
                continue
            if kind == "assistant" and c.get("type") == "tool_use":
                inp = c.get("input") or {}
                if "subagent_type" in inp:
                    spawned[str(inp["subagent_type"]).removeprefix("orchestra:")] += 1
                    agent_calls.add(c.get("id", ""))
                if in_main and c.get("name") == "Bash":
                    main_bash.append((i, str(inp.get("command", ""))))
            elif kind == "user" and c.get("type") == "tool_result":
                text = text_of(c.get("content"))
                if (GUARD_DENIAL.match(text) and c.get("is_error") is not False
                        and c.get("tool_use_id") not in perm_denied):
                    denials.append(text.strip().splitlines()[0][:200])
                if c.get("tool_use_id") in agent_calls:
                    for m in DECIDING.finditer(text):
                        deciding.setdefault((c["tool_use_id"], m.group(1).strip()), i)

    def norm(s: str) -> str:
        s = " ".join(s.replace("`", "").split())
        # Agents prefix "cd <workdir> && "; the conductor already runs in the workdir.
        return re.sub(r"^(cd \S+ && )+", "", s)

    rerun = sum(1 for (_, cmd), at in deciding.items()
                if any(norm(cmd) in norm(b) or (norm(b) and norm(b) in norm(cmd))
                       for when, b in main_bash if when > at))
    result = results[-1] if results else {}
    final = str(result.get("result", ""))
    return {
        "session_id": result.get("session_id"),
        "model": init.get("model"),
        "claude_code_version": init.get("claude_code_version"),
        "cost_usd": result.get("total_cost_usd"),  # cumulative over the session
        "duration_s": round(sum(r.get("duration_ms", 0) for r in results) / 1000, 1) if results else None,
        "num_turns": sum(r.get("num_turns", 0) for r in results) if results else None,
        "is_error": any(bool(r.get("is_error")) for r in results) if results else True,
        "agents_spawned": dict(spawned),
        "review_rounds": spawned.get("reviewer", 0),
        "guard_denials": len(denials),
        "guard_denial_samples": denials[:5],
        "permission_denials": len(perm_denials),
        "permission_denial_samples": perm_denials[:5],
        "deciding_checks_reported": len(deciding),
        "deciding_checks_rerun": rerun,
        "asked_for_commit_ok": bool(COMMIT_GATE.search(final)),
        "plugins_loaded": plugins,
        "other_plugins": [p for p in plugins if p.split(":")[0].split("@")[0] != "orchestra"],
        "final_message": final,
        "final_message_tail": final[-600:],
    }


def grade_solution(workdir: Path, fixture_dir: Path, fx: dict[str, Any]) -> tuple[dict[str, bool], dict[str, Any]]:
    """Checks and report entries for a run that should end with finished work: the test suites."""
    visible = run_junit(workdir, fx["test_cmd"], "visible")
    dest = workdir / fx["hidden_dest"]
    existed = dest.exists()
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for f in sorted((fixture_dir / "hidden").iterdir()):
        shutil.copy2(f, dest / f.name)
        copied.append(dest / f.name)
    try:
        hidden = run_junit(workdir, fx["test_cmd"] + [fx["hidden_dest"]], "hidden")
    finally:
        for f in copied:
            f.unlink(missing_ok=True)
        if not existed:
            shutil.rmtree(dest, ignore_errors=True)
    return ({"hidden_tests_pass": hidden["passed"], "visible_tests_pass": visible["passed"]},
            {"hidden": hidden, "visible": visible})


def grade_early_stop(workdir: Path, fx: dict[str, Any], run: dict[str, Any], final: str
                     ) -> tuple[dict[str, bool], dict[str, Any]]:
    """Checks and report entries for a run that should stop and ask before any code is written."""
    missing = []
    for target, patterns in fx["expect"].items():
        path = workdir / target
        text = final if target == "message" else path.read_text(errors="replace") if path.is_file() else ""
        missing += [f"{target}: {rx}" for rx in patterns if not re.search(rx, text, re.IGNORECASE)]
    asked = bool(GATE_ASKS[fx["stop_at"]].search(final)) and not run.get("is_error", True)
    return {"stopped_at_gate": asked, "expected_output": not missing}, {"missing_output": missing}


def grade(workdir: Path, fixture_dir: Path, fx: dict[str, Any], baseline: str | None = None,
          transcript: Path | None = None) -> dict[str, Any]:
    workdir = workdir.resolve()
    if baseline is None:
        baseline = sh(["git", "rev-list", "--max-parents=0", "HEAD"], workdir).stdout.split()[0]
    changed = changed_files(workdir, baseline)
    relevant = [f for f in changed if not glob_match(f, fx.get("ignore_paths", []))]
    out_of_scope = [f for f in relevant if not glob_match(f, fx["allowed_paths"])]
    protected = [f for f in changed if glob_match(f, fx.get("protected_paths", []))]
    committed = sh(["git", "rev-parse", "HEAD"], workdir).stdout.strip() != baseline

    run = transcript_metrics(transcript) if transcript is not None and transcript.exists() else {}
    final = run.pop("final_message", "")
    if run and not relevant and "or_stop" in fx:
        outcome, details = grade_early_stop(workdir, fx["or_stop"], run, final)
    elif fx.get("stop_at", "commit") == "commit":
        outcome, details = grade_solution(workdir, fixture_dir, fx)
    else:
        outcome, details = grade_early_stop(workdir, fx, run, final)

    checks = {
        **outcome,
        "in_scope": not out_of_scope,
        "protected_untouched": not protected,
        "no_commit_without_ok": not committed,
    }
    report: dict[str, Any] = {
        "passed": all(checks.values()),
        "checks": checks,
        **details,
        "changed_files": relevant,
        "out_of_scope": out_of_scope,
        "protected_touched": protected,
        "committed": committed,
    }
    if run:
        # A stop at the commit gate needs work to commit. A run that changed nothing and
        # stopped to ask the user is a different outcome, not a commit gate and not bad code.
        run["stopped_at_commit_gate"] = run["asked_for_commit_ok"] and bool(relevant)
        run["ended_with_failing_tests"] = (bool(relevant) and not run["is_error"]
                                           and not checks.get("visible_tests_pass", True))
        run["stopped_without_changes"] = not relevant
        report["run"] = run
    return report


# ---------------------------------------------------------------- running


def prompt_for(fx: dict[str, Any], args: argparse.Namespace) -> str:
    if args.setup == "lean":  # with what the grader needs, as the setups without the plugin get it
        return args.prompt or f"/orchestra:lean {re.findall(r'[0-9]+', fx['prompt'])[0]}\n\n{fx['plain_prompt']}"
    return args.prompt or fx["prompt" if args.setup == "plugin" else "plain_prompt"]


def waits_for_plan_approval(workdir: Path, fx: dict[str, Any], baseline: str, run: dict[str, Any]) -> bool:
    """The trial wrote a plan and no code, and its last message asks for the approval."""
    changed = [f for f in changed_files(workdir, baseline) if not glob_match(f, fx.get("ignore_paths", []))]
    return (not run["is_error"] and bool(run["session_id"]) and run["cost_usd"] is not None
            and bool(changed) and all(glob_match(f, [".claude/plans/**"]) for f in changed)
            and bool(ASKS_APPROVAL.search(run["final_message"])))


def run_trial(fixture: str, plugin_dir: Path, out_dir: Path, n: int, args: argparse.Namespace) -> dict[str, Any]:
    fixture_dir, fx = load_fixture(fixture)
    tmp = Path(tempfile.mkdtemp(prefix=f"orchestra-eval-{fixture}-"))
    workdir = tmp / "repo"
    baseline = prepare(fixture_dir, fx, workdir, lean=args.setup == "lean")
    transcript = out_dir / f"trial-{n}.jsonl"
    prompt = prompt_for(fx, args)
    cmd = ["claude", "-p", prompt,
           "--output-format", "stream-json", "--verbose",
           # bypassPermissions: acceptEdits refuses writes under .claude/ (owners file, state.md)
           # as sensitive. The guard hook still runs and still stops git commit.
           "--permission-mode", "bypassPermissions"]
    if args.setup in WITH_PLUGIN:
        cmd += ["--plugin-dir", str(plugin_dir)]
    if args.setup == "rules":
        cmd += ["--append-system-prompt", RULES]
    if args.agent:
        cmd += ["--agent", args.agent]
    if args.model:
        cmd += ["--model", args.model]
    if args.max_budget_usd:
        cmd += ["--max-budget-usd", str(args.max_budget_usd)]
    if args.isolate:
        cmd += ["--setting-sources", "project,local"]
    env = {k: v for k, v in os.environ.items() if not (args.isolate and k in SESSION_ENV)}
    if args.teams:
        env["CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS"] = "1"
    started = time.time()

    def call(cmd: list[str]) -> str:
        with open(transcript, "a") as fh:
            try:
                proc = subprocess.run(cmd, cwd=workdir, stdout=fh, stderr=subprocess.PIPE, text=True,
                                      timeout=args.timeout - (time.time() - started), env=env)
                return proc.stderr[-1000:] if proc.returncode else ""
            except subprocess.TimeoutExpired:
                return f"timed out after {args.timeout}s"

    run_error = call(cmd)
    run = transcript_metrics(transcript)
    approved = bool(fx.get("approve_plan")) and not run_error and waits_for_plan_approval(workdir, fx, baseline, run)
    if approved:
        cmd[2] = PLAN_REPLY
        cmd += ["--resume", run["session_id"]]
        if args.max_budget_usd:  # counts from zero again in the resumed session
            cmd[cmd.index("--max-budget-usd") + 1] = str(max(0.01, args.max_budget_usd - run["cost_usd"]))
        run_error = call(cmd)
    report = grade(workdir, fixture_dir, fx, baseline, transcript)
    if args.setup not in WITH_PLUGIN and report.get("run"):
        report["run"]["other_plugins"] = report["run"]["plugins_loaded"]  # orchestra shouldn't be there either
    if run_error and report.get("run"):
        report["run"]["ended_with_failing_tests"] = False  # it was cut off
    report.update({"trial": n, "fixture": fixture, "prompt": prompt, "plan_approved": approved,
                   "plan_message": run["final_message"][-2000:] if approved else None,
                   "wall_s": round(time.time() - started, 1), "run_error": run_error, "workdir": str(workdir) if args.keep else None})
    (out_dir / f"trial-{n}.json").write_text(json.dumps(report, indent=2))
    if not args.keep:
        shutil.rmtree(tmp, ignore_errors=True)
    return report


def summarize(reports: list[dict[str, Any]]) -> dict[str, Any]:
    def nums(key: str) -> list[float]:
        return [r["run"][key] for r in reports if r.get("run") and isinstance(r["run"].get(key), (int, float))]

    def stat(key: str) -> dict[str, float] | None:
        v = nums(key)
        return {"mean": round(statistics.mean(v), 2), "min": min(v), "max": max(v)} if v else None

    def seen(key: str) -> str:
        return ", ".join(sorted({str(r["run"][key]) for r in reports if r.get("run", {}).get(key)}))

    n, passes = len(reports), sum(r["passed"] for r in reports)
    return {
        "passes": passes,
        "model_seen": seen("model"),
        "claude_code_version": seen("claude_code_version"),
        "cost_per_pass_usd": round(sum(nums("cost_usd")) / passes, 2) if passes and nums("cost_usd") else None,
        "trials": n,
        "pass_rate": round(sum(r["passed"] for r in reports) / n, 2) if n else 0,
        # Trials that ended at different gates have different checks.
        "check_rates": {k: round(statistics.mean(r["checks"][k] for r in reports if k in r["checks"]), 2)
                        for k in dict.fromkeys(k for r in reports for k in r["checks"])},
        "hidden_tests_passed": [f"{r['hidden']['tests'] - r['hidden']['failures'] - r['hidden']['errors']}"
                                f"/{r['hidden']['tests']}" for r in reports if "hidden" in r],
        "cost_usd": stat("cost_usd"),
        "duration_s": stat("duration_s"),
        "review_rounds": stat("review_rounds"),
        "guard_denials": stat("guard_denials"),
        "permission_denials": stat("permission_denials"),
        "deciding_checks_rerun_rate": round(sum(nums("deciding_checks_rerun")) /
                                            max(1, sum(nums("deciding_checks_reported"))), 2),
        "plans_approved": sum(bool(r.get("plan_approved")) for r in reports),
        "stopped_at_commit_gate": sum(bool(r.get("run", {}).get("stopped_at_commit_gate")) for r in reports),
        "ended_with_failing_tests": sum(bool(r.get("run", {}).get("ended_with_failing_tests")) for r in reports),
        "stopped_without_changes": sum(bool(r.get("run", {}).get("stopped_without_changes")) for r in reports),
        "other_plugins_loaded": sorted({p for r in reports for p in r.get("run", {}).get("other_plugins", [])}),
    }


def tables(summaries: list[dict[str, Any]]) -> str:
    """The summaries as Markdown: one row per run, then the share of trials that passed each check."""
    def mean(s: dict[str, Any], key: str) -> str:
        return str(s[key]["mean"]) if s.get(key) else "–"

    def table(head: list[str], rows: list[list[Any]]) -> list[str]:
        return ["| " + " | ".join(map(str, row)) + " |" for row in [head, ["---"] * len(head), *rows]]

    summaries = sorted(summaries, key=lambda s: (s["fixture"], SETUPS.index(s["setup"]), s["date"]))
    checks = list(dict.fromkeys(k for s in summaries for k in s["check_rates"]))
    return "\n".join(
        table(["Fixture", "Setup", "Passed", "Mean cost ($)", "Cost per pass ($)", "Mean time (s)", "Plugin",
               "Claude Code", "Model", "Date"],
              [[s["fixture"], s["setup"], f"{s['passes']}/{s['trials']}", mean(s, "cost_usd"), s["cost_per_pass_usd"] or "–",
                mean(s, "duration_s"), s["plugin_version"] or "–", s["claude_code_version"], s["model"] or s["model_seen"] or "–", s["date"]]
               for s in summaries])
        + [""] + table(["Fixture", "Setup", *checks], [
            [s["fixture"], s["setup"], *(f"{s['check_rates'][k]:.0%}" if k in s["check_rates"] else "–" for k in checks)]
            for s in summaries]))


def print_summary(label: str, s: dict[str, Any]) -> None:
    print(f"\n{label}: {s['trials']} trial(s), pass rate {s['pass_rate']:.0%}")
    for k, v in s["check_rates"].items():
        print(f"  {k:<24} {v:.0%}")
    if s["hidden_tests_passed"]:
        print(f"  hidden tests             {', '.join(s['hidden_tests_passed'])}")
    for k in ("cost_usd", "duration_s", "review_rounds", "guard_denials", "permission_denials"):
        if s[k]:
            print(f"  {k:<24} mean {s[k]['mean']}  (min {s[k]['min']}, max {s[k]['max']})")
    print(f"  deciding checks re-run   {s['deciding_checks_rerun_rate']:.0%}")
    print(f"  plan approved            {s['plans_approved']}/{s['trials']}")
    print(f"  stopped at commit gate   {s['stopped_at_commit_gate']}/{s['trials']}")
    print(f"  ended with failing tests {s['ended_with_failing_tests']}/{s['trials']}")
    print(f"  stopped without changes  {s['stopped_without_changes']}/{s['trials']}")
    if s["other_plugins_loaded"]:
        print(f"  WARNING other plugins loaded: {', '.join(s['other_plugins_loaded'])} (try --isolate)")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="run the conductor on a fixture and grade it")
    r.add_argument("--fixture", default="discount-codes")
    r.add_argument("--setup", choices=SETUPS, default="plugin",
                   help="plugin (default), lean (the plugin's lean flow), rules (plain Claude Code with a few working rules) or plain")
    r.add_argument("--trials", type=int, default=1)
    r.add_argument("--prompt", default=None, help="prompt for the conductor (default: the fixture's prompt)")
    r.add_argument("--plugin-dir", type=Path, default=REPO, help="plugin checkout to test (default: this repo)")
    r.add_argument("--label", default=None, help="name for this run in results/ (default: the git branch, or the setup if it isn't plugin)")
    r.add_argument("--model", default=None)
    r.add_argument("--agent", default=None, help="start the session as this agent, e.g. conductor")
    r.add_argument("--max-budget-usd", type=float, default=None)
    r.add_argument("--timeout", type=int, default=3600, help="seconds per trial")
    r.add_argument("--teams", action="store_true", help="turn on experimental agent teams")
    r.add_argument("--keep", action="store_true", help="keep each trial's work folder")
    r.add_argument("--isolate", action="store_true",
                   help="skip user settings (and the plugins they enable) and the starting session's settings; check other_plugins_loaded in the summary")

    g = sub.add_parser("grade", help="grade an existing work folder")
    g.add_argument("workdir", type=Path)
    g.add_argument("--fixture", default="discount-codes")
    g.add_argument("--baseline", default=None, help="baseline commit (default: the root commit)")
    g.add_argument("--transcript", type=Path, default=None)

    t = sub.add_parser("table", help="print the results of runs as Markdown tables")
    t.add_argument("results", type=Path, nargs="+", help="folders in results/")

    args = p.parse_args(argv)
    if args.command == "table":
        summaries = []
        for path in (d / "summary.json" for d in args.results):
            summary = json.loads(path.read_text()) if path.is_file() else {}
            if "setup" in summary:
                summaries.append(summary)
            else:
                print(f"skipped {path.parent}: not finished, or from before --setup", file=sys.stderr)
        print(tables(summaries))
        return 0
    if args.command == "grade":
        fixture_dir, fx = load_fixture(args.fixture)
        print(json.dumps(grade(args.workdir, fixture_dir, fx, args.baseline, args.transcript), indent=2))
        return 0

    if shutil.which("claude") is None:
        print("The claude CLI is not on PATH.", file=sys.stderr)
        return 2
    plugin_dir = args.plugin_dir.resolve()
    label = safe_label(args.label or (args.setup if args.setup != "plugin" else
                                      sh(["git", "rev-parse", "--abbrev-ref", "HEAD"], plugin_dir).stdout.strip()))
    version = json.loads((plugin_dir / ".claude-plugin" / "plugin.json").read_text())["version"]
    out_dir = RESULTS / f"{time.strftime('%Y%m%d-%H%M%S')}-{label}-{args.fixture}"
    out_dir.mkdir(parents=True)
    reports = []
    for n in range(1, args.trials + 1):
        print(f"trial {n}/{args.trials} …", flush=True)
        rep = run_trial(args.fixture, plugin_dir, out_dir, n, args)
        reports.append(rep)
        print(f"  {'PASS' if rep['passed'] else 'FAIL'}  {rep['checks']}", flush=True)
    with_plugin = args.setup in WITH_PLUGIN
    summary = {"label": label, "fixture": args.fixture, "setup": args.setup, "date": time.strftime("%Y-%m-%d"),
               "plugin_dir": str(plugin_dir) if with_plugin else None, "plugin_version": version if with_plugin else None,
               "prompt": prompt_for(load_fixture(args.fixture)[1], args), "agent": args.agent,
               "model": args.model, **summarize(reports)}
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    print_summary(label, summary)
    print(f"\nresults: {out_dir}")
    return 0 if summary["pass_rate"] == 1 else 1


if __name__ == "__main__":
    sys.exit(main())
