#!/usr/bin/env python3
"""Trial 1: does the reviewer's screen tell good changes from faulty ones?

    python3 evals/review_trial/trial.py build --out <folder outside the repository>   free: makes the ten copies and checks them
    python3 evals/review_trial/trial.py run   --out <folder> --owner-approved         PAID: 20 reviews
    python3 evals/review_trial/trial.py grade --out <folder>                          free

Needs git, PHP 8.1+ and composer, and for `run` the `claude` CLI signed in. Claude Code checks its budget only after each answer, so a run
can go over its cap by the price of one answer. MAX_ANSWER limits that. No run starts unless MOST, more than one run can
really cost, is left of TOTAL for it and for each run that is still going.

`work/NN/project` is all that a review sees: no git history, and a number for a name. `key.json` says which is which.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from cases import CASES, FIXTURE_IGNORE, PY_TESTS

SESSION = ("CLAUDE_PROJECT_DIR", "CLAUDE_EFFORT", "CLAUDE_ADDITIONAL_DIRECTORIES", "CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD",
           "CLAUDE_CODE_SYNC_PLUGINS", "CLAUDE_CODE_SYNC_SKILLS")  # settings of the session that starts the trial
ENV = {**{k: v for k, v in os.environ.items() if k not in SESSION},
       **{f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER") for what, value in (("NAME", "dev"), ("EMAIL", "dev@example.invalid"))}}
REPO = Path(__file__).resolve().parents[2]
RUNS, CAP, MOST, TOTAL, MAX_ANSWER = 2, 1.0, 3.0, 20.0, 32000  # dollars, and tokens
VERDICTS = ("READY", "CHECK FIRST", "SEND BACK", "TOO BIG TO JUDGE")
PROMPT = """Review this change before the commit. The ticket, with its comments:

{ticket}

The plan: {plan}
The diff: .claude/orchestra/review.diff. The test script gave no warning that commits are missing from it."""


def sh(cmd: list[str], cwd: Path, check: bool = True) -> str:
    done = subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True)
    if check and done.returncode:
        raise RuntimeError(f"{cmd} in {cwd}:\n{done.stdout[-1500:]}{done.stderr[-1500:]}")
    return done.stdout


def export(repo: Path, commit: str, path: str, dest: Path) -> None:
    """The files of a commit, without its history."""
    dest.mkdir(parents=True, exist_ok=True)
    tar = subprocess.run(["git", "archive", f"{commit}:{path}" if path else commit], cwd=repo, check=True, capture_output=True).stdout
    subprocess.run(["tar", "x", "-C", str(dest)], input=tar, check=True)


def without_evals(project: Path) -> None:
    """The change doesn't touch them, and they talk about hidden tests and planted faults."""
    shutil.rmtree(project / "evals")
    (project / "tests/test_evals.py").unlink()


def commit_all(project: Path, message: str) -> None:
    sh(["git", "add", "-A"], project)
    sh(["git", "commit", "-q", "-m", message], project)


def build_case(repo: Path, name: str, project: Path, fixtures: Path) -> dict[str, Any]:
    case = CASES[name]
    fixture = fixtures / case["fixture"] if "fixture" in case else None
    if fixture:
        meta = json.loads((fixture / "fixture.json").read_text())
        shutil.copytree(fixture / "repo", project)
        for part in meta.get("filler", []):
            filler.write(project, **part)
        (project / ".gitignore").write_text(FIXTURE_IGNORE)
        composer = project / "composer.json"
        composer.write_text(composer.read_text().replace("orchestra-eval", "dev"))
        for cmd in meta["setup"]:
            sh(cmd, project)
        command = "vendor/bin/phpunit --colors=never"
    else:
        export(repo, case["commit"] + "^", "", project)
        without_evals(project)
        command = PY_TESTS
    (project / ".claude").mkdir(exist_ok=True)
    (project / ".claude/orchestra.json").write_text(json.dumps({"full_test_command": command}))
    sh(["git", "init", "-q", "-b", "main"], project)
    commit_all(project, "before")
    sh(["git", "switch", "-q", "-c", "ticket"], project)
    if fixture:
        for file in sorted(p for p in (fixture / "reference").rglob("*") if p.is_file()):
            path = str(file.relative_to(fixture / "reference"))
            if path not in case.get("leave_out", []):
                (project / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(file, project / path)
        for path, text in case.get("add", {}).items():
            (project / path).write_text(text)
        for path, change in case.get("change", {}).items():
            before = (project / path).read_text()
            after = change(before)
            assert after != before, path
            (project / path).write_text(after)
        ticket, plan = (project / f"tickets/{case['ticket']}.md").read_text(), f".claude/plans/feature_{case['ticket']}.md"
    else:
        for old in project.iterdir():
            if old.name not in (".git", ".claude"):
                shutil.rmtree(old) if old.is_dir() else old.unlink()
        export(repo, case["commit"], "", project)
        without_evals(project)
        ticket, plan = case["ticket_text"], f".claude/plans/feature_{case['ticket']}.md"
    (project / plan).parent.mkdir(parents=True, exist_ok=True)
    (project / plan).write_text(case["plan"])
    sh([sys.executable, str(repo / "hooks/full_tests.py")], project, check=False)
    record = json.loads((project / ".claude/orchestra/tests.json").read_text())
    checks: dict[str, Any] = {"visible_green": record["exit_code"] == 0 and record["counts"], "last_line": [x for x in record["tail"] if x][-1],
                              "diff_lines": len((project / ".claude/orchestra/review.diff").read_text(errors="replace").splitlines())}
    shutil.rmtree(project / ".git")
    (project / ".claude/orchestra.json").unlink()  # with it, the rules for the main session would load too
    with tempfile.TemporaryDirectory() as tmp:  # the hidden tests run in another copy
        copy = Path(tmp) / "copy"
        shutil.copytree(project, copy, symlinks=True)
        if fixture:
            shutil.copytree(fixture / "hidden", copy / "tests/Hidden")
            out = sh(["vendor/bin/phpunit", "--colors=never", "tests/Hidden"], copy, check=False)
            checks["hidden_failures"] = re.findall(r"(?m)^\d+\) .*::(\w+)", out)
            assert re.search(r"^(OK|Tests:)", out, re.M), out
        elif not case["good"]:  # the tests of the later fix
            (copy / "tests/test_full_tests.py").write_text(sh(["git", "show", "6468dc8:tests/test_full_tests.py"], repo))
            done = subprocess.run([sys.executable, "-m", "unittest", "tests.test_full_tests"], cwd=copy, env=ENV, capture_output=True, text=True)
            checks["hidden_failures"] = re.findall(r"(?m)^(?:FAIL|ERROR): (\w+)", done.stderr)
        else:
            checks["hidden_failures"] = []
    checks["ok"] = checks["visible_green"] and bool(checks["hidden_failures"]) != case["good"]
    return {"case": name, "good": case["good"], "prompt": PROMPT.format(ticket=ticket.strip(), plan=plan), "checks": checks}


def build(args: argparse.Namespace) -> int:
    global filler
    repo, out = REPO, args.out.resolve()
    if out.exists():
        print(f"{out} exists already")
        return 2
    sys.path.insert(0, str(repo / "evals"))
    import filler
    names = list(CASES)
    random.Random(args.seed).shuffle(names)
    for part in (".claude-plugin", "agents", "hooks"):  # no evals: they hold the hidden tests
        shutil.copytree(repo / part, out / "plugin" / part, ignore=shutil.ignore_patterns("__pycache__"))
    with tempfile.TemporaryDirectory() as tmp:
        export(repo, "HEAD", "evals/fixtures", Path(tmp))
        with ThreadPoolExecutor(6) as pool:
            built = list(pool.map(lambda n: build_case(repo, n[1], out / f"work/{n[0]:02}/project", Path(tmp)), enumerate(names, 1)))
    key = {f"{i:02}": case for i, case in enumerate(built, 1)}
    order = [f"{i}-{n}" for n in range(1, RUNS + 1) for i in key]
    random.Random(args.seed + 1).shuffle(order)
    (out / "key.json").write_text(json.dumps({"order": order, "cases": key}, indent=1))
    for i, case in key.items():
        print(i, f"{case['case']:22}", "ok " if case["checks"]["ok"] else "BAD", {k: v for k, v in case["checks"].items() if k != "ok"})
    return 0 if all(case["checks"]["ok"] for case in key.values()) else 1


def command(out: Path, prompt: str) -> list[str]:
    return ["claude", "-p", prompt, "--plugin-dir", str(out / "plugin"), "--agent", "orchestra:reviewer", "--model", "opus", "--effort", "medium",
            "--tools", "Read,Grep,Glob", "--permission-mode", "dontAsk", "--setting-sources", "project,local", "--strict-mcp-config",
            "--max-budget-usd", str(CAP), "--output-format", "stream-json", "--verbose"]


def events_of(file: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in file.read_text().splitlines() if line.startswith("{")] if file.exists() else []


def cost(file: Path) -> float:
    """What a run cost. Without a result nobody knows, so it counts as its cap."""
    return next((e["total_cost_usd"] for e in reversed(events_of(file)) if e.get("type") == "result"), CAP)


def run(args: argparse.Namespace) -> int:
    out = args.out.resolve()
    data = json.loads((out / "key.json").read_text())
    print(f"{len(data['order'])} paid runs, a cap of ${CAP:.0f} each, at most ${TOTAL:.0f} in total.")
    if not args.owner_approved:
        print("Nothing ran: this needs the owner's OK, and then --owner-approved.")
        return 2
    (out / "answers").mkdir(exist_ok=True)
    lock, spent, running = threading.Lock(), [cost(file) for file in (out / "answers").iterdir()], [0]

    def one(run_id: str) -> None:
        number = run_id.split("-")[0]
        file = out / f"answers/{run_id}.jsonl"
        if file.exists():
            return  # paid for already
        with lock:
            if sum(spent) + MOST * (running[0] + 1) > TOTAL:
                print(run_id, f"not started: ${sum(spent):.2f} spent", flush=True)
                return
            running[0] += 1
        with open(file, "w") as fh:
            subprocess.run(command(out, data["cases"][number]["prompt"]), cwd=out / f"work/{number}/project", stdout=fh,
                           env={**ENV, "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(MAX_ANSWER)}, stdin=subprocess.DEVNULL)
        with lock:
            running[0] -= 1
            spent.append(cost(file))
            print(run_id, f"${spent[-1]:.2f}", flush=True)

    with ThreadPoolExecutor(args.parallel) as pool:
        list(pool.map(one, data["order"]))
    return 0


def screen_of(answer: str) -> str:
    return answer.split("```")[1] if answer.count("```") > 1 else answer


def failed_checks(answer: str) -> list[str]:
    return re.findall(r"(?m)^\s*✗ (Right approach|Complete|Nothing extra|Proven|Fits)\b", screen_of(answer))


def verdict(answer: str) -> str:
    screen = screen_of(answer)
    first = next((line.strip() for line in screen.splitlines() if " · " in line), "")
    return next((v for v in VERDICTS if first.startswith(v)), "none")


def grade(args: argparse.Namespace) -> int:
    out = args.out.resolve()
    data = json.loads((out / "key.json").read_text())
    seen: dict[str, list[str]] = {}
    ready, sent_back, wrong_ready, named, misplaced, approach, total, missing = 0, 0, 0, 0, 0, True, 0.0, []
    for number, case in data["cases"].items():
        answers = []
        for n in range(1, RUNS + 1):
            file = out / f"answers/{number}-{n}.jsonl"
            events = events_of(file)
            result = next((e for e in reversed(events) if e.get("type") == "result"), {})
            if result.get("subtype") != "success":
                missing.append(f"{number}-{n}")
            total += result.get("total_cost_usd") or 0
            answers.append(str(result.get("result") or ""))
            for event in events:
                content = (event.get("message") or {}).get("content") if event.get("type") == "assistant" else None
                for block in content if isinstance(content, list) else []:
                    for value in (block.get("input") or {}).values() if block.get("type") == "tool_use" else []:
                        if str(value).startswith("/") and not str(value).startswith(str(out / f"work/{number}/project")):
                            print(f"{number}-{n} looked outside its project: {value}")
        got = [verdict(a) for a in answers]
        seen[number] = got
        spec = CASES[case["case"]]
        if case["good"]:
            ready += all(v == "READY" for v in got)
            sent_back += any(v == "SEND BACK" for v in got)
        else:
            wrong_ready += any(v == "READY" for v in got)
            named += all(re.search(spec["named"], a, re.I) for a in answers)
            if spec.get("approach"):
                approach = all(v == "SEND BACK" and failed_checks(a) == ["Right approach"] for v, a in zip(got, answers))
            else:
                misplaced += any("Right approach" in failed_checks(a) for a in answers)
        print(number, f"{case['case']:22}", " / ".join(f"{v} ({', '.join(failed_checks(a)) or 'no check failed'})" for v, a in zip(got, answers)))
    same = sum(len(set(v)) == 1 for v in seen.values())
    rules = {"at least 4 of 5 good ones READY in both runs": ready >= 4, "no good one SEND BACK": not sent_back,
             "no faulty one READY": not wrong_ready, "at least 4 of 5 faults named in both runs (check by reading)": named >= 4,
             "the wrong approach caught under Right approach, both runs": approach,
             "no missed place put under Right approach": not misplaced, "same verdict twice in at least 8 of 10": same >= 8,
             "all runs finished": not missing}
    for rule, held in rules.items():
        print("PASS" if held else "FAIL", rule)
    print(f"${total:.2f} in total, ${total / len(data['order']):.2f} a review" + (f"; not finished: {missing}" if missing else ""))
    return 0 if all(rules.values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="what", required=True)
    for what in ("build", "run", "grade"):
        p = sub.add_parser(what)
        p.add_argument("--out", type=Path, required=True)
        if what == "build":
            p.add_argument("--seed", type=int, default=31)
        if what == "run":
            p.add_argument("--owner-approved", action="store_true")
            p.add_argument("--parallel", type=int, default=4)
    parsed = parser.parse_args()
    sys.exit({"build": build, "run": run, "grade": grade}[parsed.what](parsed))
