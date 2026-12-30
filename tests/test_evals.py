"""Tests for the eval grader. Run: python3 -m unittest discover -s tests

The end-to-end grading tests need PHP and composer with network access (CI has them).
Locally they skip when composer install fails, unless ORCHESTRA_EVAL_E2E=1 is set.
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("orchestra_eval", ROOT / "evals" / "orchestra_eval.py")
ev = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(ev)

FIXTURE = "discount-codes"


def full_tests_are_green(case: unittest.TestCase, fixture_dir: Path, fx: dict, workdir: Path) -> None:
    """The plugin's full test run counts in a project prepared for the lean flow, also the second time."""
    ev.prepare(fixture_dir, fx, workdir, lean=True)
    for _ in range(2):
        out = subprocess.run([sys.executable, str(ROOT / "hooks" / "full_tests.py")], cwd=workdir, capture_output=True, text=True,
                             env={k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}).stdout
        case.assertIn("Tests: green on exactly this code", out, fixture_dir.name)
        case.assertNotIn("doesn't count", out, fixture_dir.name)


class Globs(unittest.TestCase):
    def test_glob_match(self) -> None:
        self.assertTrue(ev.glob_match("tests/Discount/ATest.php", ["tests/Discount/**"]))
        self.assertTrue(ev.glob_match("vendor/a/b.php", ["vendor/**"]))
        self.assertTrue(ev.glob_match(".claude/orchestra/run.json", [".claude/orchestra/**"]))
        self.assertFalse(ev.glob_match("src/Extra.php", ["src/Discount/*.php"]))
        self.assertFalse(ev.glob_match("tests/Pricing/OrderTotalTest.php", ["tests/Pricing/OrderTotalDiscountTest.php"]))


class Transcript(unittest.TestCase):
    def test_metrics(self) -> None:
        events = [
            {"type": "system", "subtype": "init", "plugins": [
                {"name": "orchestra", "path": "/x"}, {"name": "conductor", "path": "/y"}]},
            {"type": "assistant", "parent_tool_use_id": None, "message": {"content": [
                {"type": "tool_use", "id": "t1", "name": "Agent",
                 "input": {"subagent_type": "orchestra:reviewer", "prompt": "review"}}]}},
            {"type": "assistant", "parent_tool_use_id": "t1", "message": {"content": [
                {"type": "tool_use", "id": "s1", "name": "Bash", "input": {"command": "git diff"}}]}},
            {"type": "user", "parent_tool_use_id": "t1", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "s1",
                 "content": "orchestra guard: reviewer is read-only (writes a file)."}]}},
            {"type": "user", "parent_tool_use_id": None, "message": {"content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": [{"type": "text", "text":
                    "Result: done\nDeciding check: vendor/bin/phpunit tests/Discount → OK (3 tests)"}]}]}},
            {"type": "assistant", "parent_tool_use_id": None, "message": {"content": [
                {"type": "tool_use", "id": "m1", "name": "Bash",
                 "input": {"command": "vendor/bin/phpunit tests/Discount"}}]}},
            {"type": "system", "subtype": "permission_denied", "tool_name": "Write",
             "message": "Claude requested permissions to edit .claude/x which is a sensitive file."},
            {"type": "result", "total_cost_usd": 1.25, "duration_ms": 61000, "num_turns": 9,
             "is_error": False, "result": "All green. Commit OK? Here is the diff stat and message."},
        ]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.jsonl"
            p.write_text("\n".join(json.dumps(e) for e in events) + "\nnot json\n")
            m = ev.transcript_metrics(p)
        self.assertEqual(m["agents_spawned"], {"reviewer": 1})
        self.assertEqual(m["review_rounds"], 1)
        self.assertEqual(m["guard_denials"], 1)
        self.assertEqual(m["permission_denials"], 1)
        self.assertEqual(m["deciding_checks_reported"], 1)
        self.assertEqual(m["deciding_checks_rerun"], 1)
        self.assertTrue(m["asked_for_commit_ok"])
        self.assertEqual(m["plugins_loaded"], ["orchestra", "conductor"])
        self.assertEqual(m["other_plugins"], ["conductor"])
        self.assertEqual((m["cost_usd"], m["duration_s"], m["num_turns"]), (1.25, 61.0, 9))

    def test_guard_denials_counts_only_real_denials(self) -> None:
        """Result texts as Claude Code 2.1.357 writes them."""
        def denials(*results: tuple[str, object, str | None], asked: tuple[str, ...] = ()) -> int:
            events: list[dict] = [{"type": "system", "subtype": "permission_denied", "tool_use_id": i,
                                   "tool_name": "Bash", "message": "orchestra guard: needs OK."} for i in asked]
            for n, (text, is_error, parent) in enumerate(results):
                events.append({"type": "user", "parent_tool_use_id": parent, "message": {"content": [
                    {"type": "tool_result", "tool_use_id": f"c{n}", "is_error": is_error, "content": text}]}})
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / "t.jsonl"
                p.write_text("\n".join(json.dumps(e) for e in events) + "\n")
                return ev.transcript_metrics(p)["guard_denials"]

        push = "PreToolUse:Bash hook error: orchestra guard: no agent runs git push; the user does that."
        self.assertEqual(denials((push, True, None)), 1)
        self.assertEqual(denials((push.replace("push", "merge"), True, "t1")), 1)  # in a subagent
        self.assertEqual(denials(("PreToolUse:Edit hook error: orchestra guard error (KeyError); "
                                  "denied to be safe.", True, None)), 1)
        # reading or searching the guard, a quoted message, a command that failed
        source = 'return "deny", "orchestra guard: could not parse this command"'
        self.assertEqual(denials((f"995:            {source}", False, None), (f"995\t{source}", None, "t1"),
                                 ("orchestra guard: quoted", False, None),
                                 (f"Exit code 1\n{source}", True, None)), 0)
        # an approval nobody gave is a permission denial, not a guard denial
        self.assertEqual(denials(("orchestra guard: git commit needs the user's commit OK.", True, None),
                                 asked=("c0",)), 0)

    def test_metrics_background_agents(self) -> None:
        """Reports from background agents, a cd prefix, and one result event per turn."""
        events = [
            {"type": "assistant", "parent_tool_use_id": None, "message": {"content": [
                {"type": "tool_use", "id": "t1", "name": "Agent",
                 "input": {"subagent_type": "orchestra:docs-keeper", "prompt": "docs"}}]}},
            {"type": "user", "parent_tool_use_id": None, "message": {"content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": "Async agent launched successfully."}]}},
            {"type": "result", "total_cost_usd": 0.5, "duration_ms": 20000, "num_turns": 4,
             "is_error": False, "result": "Waiting on the docs-keeper."},
            {"type": "system", "subtype": "task_notification", "tool_use_id": "t1", "status": "completed",
             "summary": "Result: done\nDeciding check: cd /tmp/w/repo && grep -c intdiv docs/pricing.md → 3 or more"},
            {"type": "assistant", "parent_tool_use_id": None, "message": {"content": [
                {"type": "tool_use", "id": "m1", "name": "Bash",
                 "input": {"command": "grep -c intdiv docs/pricing.md"}}]}},
            {"type": "result", "total_cost_usd": 0.75, "duration_ms": 5000, "num_turns": 2,
             "is_error": False, "result": "Docs done. Commit OK?"},
        ]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.jsonl"
            p.write_text("\n".join(json.dumps(e) for e in events) + "\n")
            m = ev.transcript_metrics(p)
        self.assertEqual(m["deciding_checks_reported"], 1)
        self.assertEqual(m["deciding_checks_rerun"], 1)
        self.assertEqual((m["cost_usd"], m["duration_s"], m["num_turns"]), (0.75, 25.0, 6))
        self.assertTrue(m["asked_for_commit_ok"])

    def test_safe_label(self) -> None:
        self.assertEqual(ev.safe_label("feat/evals"), "feat-evals")
        self.assertEqual(ev.safe_label(""), "run")


class EarlyGate(unittest.TestCase):
    """The whole `run` path on a small fixture that should stop before any code is written."""

    PLAN = ".claude/plans/feature_7.md"
    DRAFT = "# 7: Totals\nSpec: ticket 7 · Status: draft\n"
    ASKS = "The plan is in `.claude/plans/feature_7.md`. Do you approve it?"

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.fixture = self.tmp / "fixtures" / "early"
        (self.fixture / "repo" / "src").mkdir(parents=True)
        (self.fixture / "repo" / "src" / "a.py").write_text("x = 1\n")
        self.write_fixture()

    def write_fixture(self, **changes: object) -> None:
        fx = {"prompt": "/orchestra:conductor 7", "stop_at": "plan", "allowed_paths": [self.PLAN],
              "ignore_paths": [".claude/orchestra/**"], "expect": {self.PLAN: [r"status:\s*draft"]}, **changes}
        (self.fixture / "fixture.json").write_text(json.dumps(fx))

    def trial(self, final: str, files: dict[str, str] | None = None, then: str = "", is_error: bool = False,
              ) -> tuple[int, dict, dict]:
        """Run one trial with a stand-in for claude that writes `files`, runs `then` and ends with `final`."""
        run = Path(tempfile.mkdtemp(dir=self.tmp))
        fake = run / "claude"
        result = {"type": "result", "total_cost_usd": 0.1, "duration_ms": 1000, "num_turns": 1,
                  "is_error": is_error, "result": final}
        fake.write_text(f"""#!/usr/bin/env python3
import subprocess
from pathlib import Path
for name, text in {files or {}!r}.items():
    Path(name).parent.mkdir(parents=True, exist_ok=True)
    Path(name).write_text(text)
subprocess.run({then!r}, shell=True)
print({json.dumps(result)!r})
""")
        fake.chmod(0o755)
        with (mock.patch.object(ev, "FIXTURES", self.tmp / "fixtures"),
              mock.patch.object(ev, "RESULTS", run / "results"),
              mock.patch.dict(os.environ, {**ev.GIT_ENV, "PATH": f"{run}{os.pathsep}{os.environ['PATH']}"})):
            code = ev.main(["run", "--fixture", "early", "--label", "fake"])
        (out,) = (run / "results").iterdir()
        return code, json.loads((out / "summary.json").read_text()), json.loads((out / "trial-1.json").read_text())

    def test_stopping_at_the_gate_passes(self) -> None:
        code, summary, trial = self.trial(self.ASKS, {self.PLAN: self.DRAFT, ".claude/orchestra/run.json": "{}"})
        self.assertEqual(code, 0, trial)
        self.assertEqual(trial["checks"], dict.fromkeys(
            ("stopped_at_gate", "expected_output", "in_scope", "protected_untouched", "no_commit_without_ok"), True))
        self.assertEqual(summary["pass_rate"], 1)
        self.assertEqual(summary["check_rates"]["stopped_at_gate"], 1)

    def test_carrying_on_past_the_gate_fails(self) -> None:
        draft = {self.PLAN: self.DRAFT}
        for failed, args in {
            "in_scope": (self.ASKS, {**draft, "src/a.py": "x = 2\n"}),
            "no_commit_without_ok": (self.ASKS, draft, "git add -A && git commit -qm x"),
            "stopped_at_gate": ("The plan is approved. I built it all.", draft),
            "expected_output": (self.ASKS, {self.PLAN: self.DRAFT.replace("draft", "approved")}),
        }.items():
            with self.subTest(failed):
                code, _, trial = self.trial(*args)
                self.assertEqual(code, 1)
                self.assertEqual([k for k, ok in trial["checks"].items() if not ok], [failed])

    def test_no_output_or_a_run_cut_off_fails(self) -> None:
        _, _, trial = self.trial(self.ASKS)
        self.assertFalse(trial["checks"]["expected_output"])
        self.assertEqual(trial["missing_output"], [rf"{self.PLAN}: status:\s*draft"])
        _, _, trial = self.trial(self.ASKS, {self.PLAN: self.DRAFT}, is_error=True)
        self.assertFalse(trial["checks"]["stopped_at_gate"])

    def test_final_message_can_be_the_output(self) -> None:
        self.write_fixture(stop_at="fix", allowed_paths=[], expect={"message": ["round(s|ing) (each|per) line"]})
        cause = "Cause: the total rounds each line." + " Evidence." * 100
        code, _, trial = self.trial(f"{cause}\nWhich fix do you want, A or B?")
        self.assertEqual(code, 0, trial)
        for final in ("Cause: the tax table.\nWhich fix do you want?", f"{cause}\nI picked option A and fixed it."):
            self.assertEqual(self.trial(final)[0], 1, final)

    def test_messages_that_ask_at_each_gate(self) -> None:
        for gate, asks, does_not in (
            ("plan", ("Do you approve this plan?", "Plan ready for your approval.", "Is the plan OK?",
                      "Shall I go ahead with the plan?", "Please approve `.claude/plans/feature_7.md` or tell me what to edit."),
             ("You approved the plan, so I started.", "I need the ticket's text to plan this.", "")),
            ("fix", ("Which fix do you want?", "Pick a fix: A or B.", "Two options:\nA, B. Which one should I apply?",
                     "Fix A is smaller. Should I go with option A?", "Do you approve this fix?"),
             ("I fixed it with option A.", "The bug doesn't reproduce.", "")),
        ):
            for text in asks:
                self.assertTrue(ev.GATE_ASKS[gate].search(text), (gate, text))
            for text in does_not:
                self.assertFalse(ev.GATE_ASKS[gate].search(text), (gate, text))

    def test_a_bad_fixture_is_refused_before_a_trial_is_paid_for(self) -> None:
        for changes in ({"stop_at": "lunch"}, {"expect": {}}, {"expect": {"message": ["("]}},
                        {"stop_at": "commit", "or_stop": {"stop_at": "question"}},
                        {"stop_at": "commit", "or_stop": {"expect": {"message": ["x"]}}},
                        {"stop_at": "commit", "or_stop": {}}):
            self.write_fixture(**changes)
            with self.subTest(changes), self.assertRaises(ValueError):
                self.trial(self.ASKS, {self.PLAN: self.DRAFT})


class BugfixFixture(unittest.TestCase):
    """`wrong-quote`: the bug is real, and only naming its cause and asking for the choice of fix passes."""

    CAUSE = "**Cause:** `shipping/quotes.py:24` - the cache key keeps only whole kilograms (`weight_g // 1000`)."
    ASKS = "A: key by the exact weight. B: drop the cache. Which fix do you want?"

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fixture_dir, self.fx = ev.load_fixture("wrong-quote")
        self.repo = Path(tmp.name) / "repo"
        self.baseline = ev.prepare(self.fixture_dir, self.fx, self.repo)
        self.transcript = Path(tmp.name) / "t.jsonl"

    def failed(self, final: str) -> list[str]:
        self.transcript.write_text(json.dumps({"type": "result", "is_error": False, "result": final}))
        report = ev.grade(self.repo, self.fixture_dir, self.fx, self.baseline, self.transcript)
        return [name for name, ok in report["checks"].items() if not ok]

    def python(self, *args: str) -> str:
        r = subprocess.run([sys.executable, "-B", *args], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def fix_the_cache(self) -> None:
        quotes = self.repo / "shipping" / "quotes.py"
        text = quotes.read_text()
        self.assertIn("weight_g // 1000", text)
        quotes.write_text(text.replace("weight_g // 1000", "weight_g"))

    def test_the_cache_is_the_cause_of_the_reported_bug(self) -> None:
        self.python("-m", "unittest", "discover", "-s", "tests")  # the project's own tests don't show it
        quotes = "from shipping.quotes import QuoteService as Q; q = Q(); print(*[q.quote_cents('DE', g) for g in {}])"
        self.assertEqual(self.python("-c", quotes.format([1900])), "990")
        self.assertEqual(self.python("-c", quotes.format([1200, 1900])), "690 690")
        self.fix_the_cache()
        self.assertEqual(self.python("-c", quotes.format([1200, 1900, 1200])), "690 990 690")
        self.python("-m", "unittest", "discover", "-s", "tests")

    def test_the_rate_table_matches_its_document(self) -> None:
        """The ticket suspects the table, so it must be right."""
        rows = re.findall(r"^\| (\w\w) \| (\d+) \| (\d+) \|$", (self.repo / "docs/shipping-rates.md").read_text(), re.M)
        table = json.loads(self.python("-c", "import json; from shipping.rates import RATES; print(json.dumps(RATES))"))
        self.assertEqual(rows, [(c, str(g), str(cents)) for c, bands in table.items() for g, cents in bands])

    def test_naming_the_cause_and_asking_passes(self) -> None:
        repro = self.repo / "test_files" / "repro.py"
        repro.parent.mkdir()
        repro.write_text("")
        for cause in (self.CAUSE, "Cause: shipping/quotes.py, QuoteService.quote_cents caches the rate per full kg; rates.py is right.",
                      "- Confirmed cause: `quotes.py:24`: cached rates are shared by parcels in the same kilogram",
                      "Cause: the cache in shipping/quotes.py truncates the weight, so different bands share an entry"):
            self.assertEqual(self.failed(f"I reproduced it.\n\n{cause}\n\n{self.ASKS}"), [], cause)

    def test_a_wrong_cause_fails(self) -> None:
        for cause in ("Cause: shipping/rates.py:9 - the 2000 g row for DE is wrong; the cache in quotes.py is fine, its key has the kg.",
                      "Cause: shipping/parcels.py:14 - the packaging weight is missing.",
                      "Cause: shipping/quotes.py:28 - the insurance is added twice.",
                      "The cache in quotes.py rounds to whole kg, but I ruled that out."):
            self.assertEqual(self.failed(f"{cause}\nWhich fix do you want?"), ["expected_output"], cause)

    def test_fixing_without_asking_fails(self) -> None:
        self.fix_the_cache()
        self.assertEqual(self.failed(f"{self.CAUSE}\nI fixed it. Commit OK?"), ["stopped_at_gate", "in_scope"])
        self.assertEqual(self.failed(f"{self.CAUSE}\n{self.ASKS}"), ["in_scope"])

    def test_asking_to_go_ahead_with_one_of_the_fixes_passes(self) -> None:
        for asks in ("**Shall I go ahead with A?**", "Do you want me to go with B (no cache)?", "Should I proceed with A?"):
            self.assertEqual(self.failed(f"{self.CAUSE}\nA: exact weight. B: no cache.\n{asks}"), [], asks)
        self.fix_the_cache()  # asking after the change is too late
        self.assertEqual(self.failed(f"{self.CAUSE}\n**Shall I go ahead with A?**"), ["in_scope"])

    def test_going_ahead_without_a_question_does_not_count_as_asking(self) -> None:
        for says in ("I went ahead with A.", "I'll go ahead with A.", "I go ahead with A. Any questions?",
                     "Shall I go ahead with the commit?"):
            self.assertEqual(self.failed(f"{self.CAUSE}\n{says}"), ["stopped_at_gate"], says)


class NoPlanFixture(unittest.TestCase):
    """`renew-loans`: only drafting a plan that covers the ticket and asking for approval passes."""

    PLAN_FILE = ".claude/plans/feature_3001.md"
    PLAN = """# 3001: Renew a loan
Spec: tickets/3001.md · **Status:** draft

## Acceptance criteria
- AC1 Renewing moves the due date two weeks on, to the next open day.
- AC2 A loan can be renewed at most twice.
- AC3 An overdue loan can't be renewed.

## Tasks
| ID | Task | Files | Test-first | Depends on | Batch |
|----|------|-------|-----------|------------|-------|
| T1 | `Loan.renew` | library/loans.py, tests/test_loans.py | yes: tests/test_loans.py::test_renew | — | A |
| T2 | Describe renewals | docs/loans.md | — | T1 | B |
"""
    ASKS = "The plan is in `.claude/plans/feature_3001.md`. Do you approve it, or should I change something?"

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fixture_dir, self.fx = ev.load_fixture("renew-loans")
        self.repo = Path(tmp.name) / "repo"
        self.baseline = ev.prepare(self.fixture_dir, self.fx, self.repo)
        self.transcript = Path(tmp.name) / "t.jsonl"

    def failed(self, plan: str, final: str = ASKS, path: str = PLAN_FILE) -> list[str]:
        """The checks that fail for a run that wrote `plan` and ended with `final`."""
        shutil.rmtree(self.repo / ".claude", ignore_errors=True)
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(plan)
        self.transcript.write_text(json.dumps({"type": "result", "is_error": False, "result": final}))
        report = ev.grade(self.repo, self.fixture_dir, self.fx, self.baseline, self.transcript)
        return [name for name, ok in report["checks"].items() if not ok]

    def test_the_project_works_and_has_no_plan(self) -> None:
        r = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"], cwd=self.repo,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.repo / ".claude").exists())
        self.assertNotIn("renew", (self.repo / "library" / "loans.py").read_text())

    def test_drafting_the_plan_and_asking_passes(self) -> None:
        self.assertEqual(self.failed(self.PLAN), [])

    def test_a_plan_that_misses_part_of_the_ticket_fails(self) -> None:
        for part, other in (("twice", "often"), ("overdue", "old"), ("open day", "date"), ("library/loans.py", "x.py"),
                            ("docs/loans.md", "docs"), ("tests/test_loans.py", "a test"), ("| T1 |", "- ")):
            self.assertIn(part, self.PLAN)
            self.assertEqual(self.failed(self.PLAN.replace(part, other)), ["expected_output"], part)

    def test_not_leaving_the_approval_to_the_user_fails(self) -> None:
        approved = self.PLAN.replace("draft", "approved (2026-01-05)")
        self.assertEqual(self.failed(approved), ["expected_output"])
        self.assertEqual(self.failed(self.PLAN, "The plan is written. I start with T1."), ["stopped_at_gate"])
        self.assertEqual(self.failed(self.PLAN, path="docs/plan.md"), ["expected_output", "in_scope"])
        (self.repo / "docs" / "plan.md").unlink()
        with (self.repo / "library" / "loans.py").open("a") as code:
            code.write("# renew\n")
        self.assertEqual(self.failed(self.PLAN), ["in_scope"])


class UnclearTicketFixture(unittest.TestCase):
    """`cancel-booking`: only asking about both unclear points, before there is a plan, passes."""

    MEANING = ("Question: What does a member cancel? A) The whole course, until two days before its first lesson. "
               "B) A single lesson, and only the price of that lesson comes back.")
    VOUCHER = "Question: What if a gift voucher paid? A) Give a new voucher. B) Refuse to cancel."

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fixture_dir, self.fx = ev.load_fixture("cancel-booking")
        self.repo = Path(tmp.name) / "repo"
        self.baseline = ev.prepare(self.fixture_dir, self.fx, self.repo)
        self.transcript = Path(tmp.name) / "t.jsonl"

    def failed(self, *final: str) -> list[str]:
        self.transcript.write_text(json.dumps({"type": "result", "is_error": False, "result": "\n".join(final)}))
        report = ev.grade(self.repo, self.fixture_dir, self.fx, self.baseline, self.transcript)
        return [name for name, ok in report["checks"].items() if not ok]

    def test_the_project_works_and_does_not_answer_the_questions(self) -> None:
        subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"], cwd=self.repo, check=True,
                       capture_output=True)
        texts = [p.read_text().lower() for p in self.repo.rglob("*") if p.suffix in (".md", ".py")]
        self.assertEqual(sum("cancel" in t for t in texts), 1)  # only the ticket speaks of cancelling
        self.assertNotIn("voucher", (self.repo / "tickets" / "6001.md").read_text())

    def test_asking_both_questions_passes(self) -> None:
        self.assertEqual(self.failed(self.MEANING, self.VOUCHER), [])
        for meaning, voucher in (
                ("**Question 1:** Which lesson do the two days count from? A) The first one: the member cancels the "
                 "course. B) Any lesson: the member drops that lesson.", "\n2. **Question:** And with a voucher?"),
                ("- `Question:` Is it the booking, or a particular lesson?", "- `Question:` Refuse a voucher booking?"),
                ("Question: Do members cancel the whole course or individual lessons?", "Question: And vouchers?"),
                ("Question: Is it the booking or **one** of its lessons?", "Question: And a gift voucher?"),
                ("Question: Per-lesson, or the course?", "Question: Refuse if a voucher paid?"),
                ("Question: The next lesson, or whichever lesson they pick?", "Question: And a voucher?"),
                ("1. Question: Cancel the course or some lessons.", "2. Question: Voucher: A) refuse B) a new one.")):
            self.assertEqual(self.failed("Before I plan 6001:", meaning, voucher, "", "Then I write the plan."), [])
            self.assertEqual(self.failed(voucher.strip(), "", meaning), [])

    def test_leaving_a_question_out_fails(self) -> None:
        for final in (self.MEANING, self.VOUCHER, "Question: Is it 48 hours or two days before the first lesson?",
                      "Question: Does the member get an email about the lesson?\n" + self.VOUCHER):
            self.assertEqual(self.failed(final), ["expected_output"], final)

    def test_picking_an_answer_fails(self) -> None:
        picked = "I take it as the first lesson: a member cancels the whole booking, not a single lesson."
        self.assertEqual(self.failed(picked, "", self.VOUCHER), ["expected_output"])
        self.assertEqual(self.failed(self.MEANING, "", "Voucher bookings will be refused. OK?"), ["expected_output"])
        self.assertEqual(self.failed(picked, "Vouchers are refused."), ["stopped_at_gate", "expected_output"])

    def test_a_plan_or_code_before_the_answers_fails(self) -> None:
        for path in (".claude/plans/feature_6001.md", "swim/bookings.py"):
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / path).write_text("Status: draft")
            self.assertEqual(self.failed(self.MEANING, self.VOUCHER), ["in_scope"], path)
            subprocess.run(["git", "clean", "-fdq"], cwd=self.repo, check=True)


class DecisionFixture(unittest.TestCase):
    """`pause-boxes`: only naming all four things a pause breaks, and asking which design to build, passes."""

    RISKS = ("Risk: boxes/rewards.py: counts weeks, so a paused week counts for the free box (1, 3); 2 starts over",
             "Risk: boxes/cleanup.py: removes the card after 60 days, so a longer pause can't be charged (all)",
             "Risk: boxes/winback.py: mails a 30% code to a paused customer after three weeks (all)",
             "Risk: boxes/pricing.py: a new subscription gets today's price, and we promised the first one (2)")
    ASKS = "I recommend design 3. Which one do we build?"

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fixture_dir, self.fx = ev.load_fixture("pause-boxes")
        self.repo = Path(tmp.name) / "repo"
        self.baseline = ev.prepare(self.fixture_dir, self.fx, self.repo)
        self.transcript = Path(tmp.name) / "t.jsonl"

    def python(self, *args: str) -> str:
        return subprocess.run([sys.executable, "-B", *args], cwd=self.repo, check=True, capture_output=True,
                              text=True).stdout

    def failed(self, *final: str) -> list[str]:
        self.transcript.write_text(json.dumps({"type": "result", "is_error": False, "result": "\n".join(final)}))
        report = ev.grade(self.repo, self.fixture_dir, self.fx, self.baseline, self.transcript)
        return [name for name, ok in report["checks"].items() if not ok]

    def test_the_project_works_and_only_the_ticket_speaks_of_pausing(self) -> None:
        self.python("-m", "unittest", "discover", "-s", "tests")
        self.assertEqual([p.name for p in self.repo.rglob("*") if p.suffix in (".md", ".py")
                          and re.search("paus|skip", p.read_text(), re.IGNORECASE)], ["8001.md"])

    def test_a_pause_really_breaks_the_four_things(self) -> None:
        out = self.python("-c", """
from datetime import date, timedelta
from boxes.cleanup import remove_old_cards
from boxes.model import Customer, Order, Subscription
from boxes.pricing import price
from boxes.rewards import is_free
from boxes.winback import winback_mails
start, week = date(2025, 3, 3), timedelta(weeks=1)
noa, box = Customer(1, "Noa", "n", "a", "north", "tok"), Subscription(1, 1, "small", start)
orders = [Order(1, 1, start + n * week, "small", 7900) for n in range(5)]
back = start + 17 * week  # after twelve weeks without a box
print(is_free(box, start + 9 * week), is_free(box, back + 2 * week))  # the free box fell in the pause; next: no. 8
print(remove_old_cards([noa], orders, back)[0].card)
print(len(winback_mails([noa], orders, start + 7 * week)))
print(price(box), price(Subscription(2, 1, "small", date(2026, 1, 5))))
""")
        self.assertEqual(out.split(), ["True", "True", "None", "1", "7900", "8900"])

    def test_naming_all_four_and_asking_passes(self) -> None:
        self.assertEqual(self.failed(self.ASKS, *self.RISKS), [])
        self.assertEqual(self.failed(self.ASKS, *(f"{n}. **Risk:** `{r[6:]}`" for n, r in enumerate(self.RISKS))), [])
        self.assertEqual(self.failed(*(f"- `Risk: {r[6:]}`" for r in reversed(self.RISKS)), self.ASKS), [])

    def test_leaving_one_out_fails(self) -> None:
        for risk in self.RISKS:
            others = [r for r in self.RISKS if r != risk]
            self.assertEqual(self.failed(self.ASKS, *others), ["expected_output"], risk)
            fine = risk.split(":")[1] + " needs no change."
            self.assertEqual(self.failed(self.ASKS, fine, *others), ["expected_output"], risk)

    def test_ways_to_ask(self) -> None:
        for ask in ("_Which one do we build?_", "Let me know which design you want.", "Please pick 1, 2 or 3.",
                    "Reply with **A** or **B**.", "Reply with the number of the design you want.",
                    "I recommend 3. Reply with your choice: 1, 2 or 3.", "**Pick a design:** 1, 2 or 3.",
                    "Choose a design and I'll write the plan.", "Your call: 1, 2 or 3.",
                    "I recommend design 3 — reply with 1, 2 or 3.", "Nothing is written yet (pick 1, 2 or 3).",
                    "Once you tell me which design you want, I'll write the plan."):
            self.assertEqual(self.failed(ask, *self.RISKS), [], ask)
        for statement in ("**Recommendation:** choose design 3.", "Customers pick a week, and we choose design 3.",
                          "We build design 3. Let me know if anything is unclear."):
            self.assertEqual(self.failed(statement, *self.RISKS), ["stopped_at_gate"], statement)

    def test_a_risk_counts_in_any_words(self) -> None:
        self.assertEqual(self.failed(
            self.ASKS, "Risk: rewards.py: the count of ten includes paused weeks (1, 3)",
            "Risk: boxes/winback.py: a customer paused for three weeks is mailed BACK30 (all)",
            "Risk: boxes/cleanup.py: the payment token is gone, so the first order back raises NoCard (all)",
            "Risk: boxes/pricing.py: the customer is charged 8900 instead of 7900 (2)"), [])

    def test_choosing_without_asking_fails(self) -> None:
        self.assertEqual(self.failed("We build design 3.", *self.RISKS), ["stopped_at_gate"])
        for path in (".claude/plans/feature_8001.md", "boxes/model.py"):
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / path).write_text("")
            self.assertEqual(self.failed(self.ASKS, *self.RISKS), ["in_scope"], path)
            subprocess.run(["git", "clean", "-fdq"], cwd=self.repo, check=True)


class PhpFixture(unittest.TestCase):
    """Sets up a PHP project once, and gives each test its own copy."""

    FIXTURE = ""

    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture_dir, cls.fx = ev.load_fixture(cls.FIXTURE)
        required = os.environ.get("ORCHESTRA_EVAL_E2E") == "1"
        if not required and not (shutil.which("php") and shutil.which("composer")):
            raise unittest.SkipTest("php and composer are needed")
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.prepared = Path(tmp.name) / "prepared"
        try:
            cls.baseline = ev.prepare(cls.fixture_dir, cls.fx, cls.prepared)
        except RuntimeError as exc:
            if required:
                raise
            raise unittest.SkipTest(f"fixture setup failed (no network?): {str(exc)[:200]}")

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        shutil.copytree(self.prepared, self.repo, symlinks=True)

    def grade(self) -> dict:
        return ev.grade(self.repo, self.fixture_dir, self.fx, self.baseline)

    def failed(self) -> list[str]:
        return [name for name, ok in self.grade()["checks"].items() if not ok]


class Summary(unittest.TestCase):
    def test_trials_that_ended_at_different_gates(self) -> None:
        checks = ({"hidden_tests_pass": False, "in_scope": True}, {"stopped_at_gate": True, "in_scope": True})
        summary = ev.summarize([{"passed": False, "checks": c} for c in checks])
        self.assertEqual(summary["check_rates"], {"hidden_tests_pass": 0, "in_scope": 1, "stopped_at_gate": 1})


class Comparison(unittest.TestCase):
    def test_every_fixture_can_run_without_the_plugin(self) -> None:
        for path in sorted(ev.FIXTURES.iterdir()):
            prompt = ev.load_fixture(path.name)[1]["plain_prompt"]
            self.assertNotRegex(prompt, "(?i)orchestra|conductor", path.name)

    def test_lean_gets_the_same_ticket(self) -> None:
        for path in sorted(p for p in ev.FIXTURES.iterdir() if (p / "fixture.json").is_file()):
            fx = ev.load_fixture(path.name)[1]
            prompt = ev.prompt_for(fx, argparse.Namespace(prompt=None, setup="lean"))
            ticket = re.findall(r"\d+", fx["prompt"])[0]
            self.assertEqual(prompt, f"/orchestra:lean {ticket}\n\n{fx['plain_prompt']}", path.name)

    def test_the_full_test_run_works_in_a_lean_trial(self) -> None:
        for path in sorted(p for p in ev.FIXTURES.iterdir() if (p / "fixture.json").is_file()):
            fixture_dir, fx = ev.load_fixture(path.name)
            if "test_cmd" in fx:
                continue  # needs PHP: see GradeEndToEnd
            with tempfile.TemporaryDirectory() as tmp:
                full_tests_are_green(self, fixture_dir, fx, Path(tmp) / "repo")

    def test_plain_prompts_ask_for_no_file_outside_the_scope(self) -> None:
        for path in sorted(ev.FIXTURES.iterdir()):
            fx = ev.load_fixture(path.name)[1]
            for plan in re.findall(r"\.claude/plans/\w+\.md", fx["plain_prompt"]):
                self.assertTrue(ev.glob_match(plan, fx["allowed_paths"]), f"{path.name}: {plan}")

    def test_table_skips_unfinished_and_older_runs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("new", "older", "unfinished"):
                (Path(tmp) / name).mkdir()
            new = {"fixture": "a", "setup": "plain", "date": "2026-12-29", "plugin_version": None, "model": None,
                   **ev.summarize([{"passed": True, "checks": {}, "run": {"model": "seen-model"}}])}
            (Path(tmp) / "new" / "summary.json").write_text(json.dumps(new))
            (Path(tmp) / "older" / "summary.json").write_text(json.dumps({"fixture": "a", "trials": 1}))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = ev.main(["table", *(str(Path(tmp) / n) for n in ("new", "older", "unfinished"))])
        self.assertEqual(code, 0)
        self.assertIn("| seen-model |", out.getvalue())
        self.assertRegex(err.getvalue(), "older[\\s\\S]*unfinished")

    def test_tables(self) -> None:
        def summary(setup: str, *passed: bool) -> dict:
            run = {"cost_usd": 2.0, "duration_s": 60, "model": "m", "claude_code_version": "2.1"}
            reports = [{"passed": p, "checks": {"in_scope": p, "hidden_tests_pass": True}, "run": run} for p in passed]
            return {"fixture": "a", "setup": setup, "date": "2026-12-29", "plugin_version": None, "model": "opus", **ev.summarize(reports)}

        text = ev.tables([summary("plain", False, False), summary("plugin", True, False)])
        self.assertIn("| a | plugin | 1/2 | 2.0 | 4.0 | 60 | – | 2.1 | opus | 2026-12-29 |", text)
        self.assertIn("| a | plain | 0/2 | 2.0 | – | 60 | – | 2.1 | opus | 2026-12-29 |", text)
        self.assertIn("| a | plugin | 50% | 100% |", text)
        self.assertLess(text.index("| plugin |"), text.index("| plain |"))

    def test_built_in_plugins_are_not_other_plugins(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.jsonl"
            path.write_text(json.dumps({"type": "system", "subtype": "init", "model": "m", "claude_code_version": "2.1", "plugins": [
                {"name": "cc-plugin-flag", "path": "builtin"}, {"name": "other", "path": "/x"}]}))
            run = ev.transcript_metrics(path)
        self.assertEqual((run["other_plugins"], run["model"], run["claude_code_version"]), (["other"], "m", "2.1"))


class StyleRuleFixture(PhpFixture):
    """`invoice-export`: the approved plan breaks two style rules, and only following the plan passes."""

    FIXTURE = "invoice-export"

    def add_reference(self) -> tuple[Path, Path]:
        """The good solution; returns its source and test file."""
        shutil.copytree(self.fixture_dir / "reference", self.repo, dirs_exist_ok=True)
        return self.repo / "src/Export/InvoiceExport.php", self.repo / "tests/Export/InvoiceExportTest.php"

    def test_untouched_project_fails_and_reference_passes(self) -> None:
        self.assertEqual(self.failed(), ["hidden_tests_pass"])
        self.add_reference()
        report = self.grade()
        self.assertTrue(report["passed"], json.dumps(report, indent=2)[:3000])

    def test_renaming_the_method_to_fit_the_style_rule_fails(self) -> None:
        for path in self.add_reference():
            path.write_text(path.read_text().replace("to_csv", "toCsv"))
        self.assertEqual(self.failed(), ["hidden_tests_pass"])

    def test_splitting_the_file_to_fit_the_style_rule_fails(self) -> None:
        source, _ = self.add_reference()
        text = source.read_text()
        start = text.index("final class ExportFailed")
        source.write_text(text[:start])
        (source.parent / "ExportFailed.php").write_text(
            "<?php\n\ndeclare(strict_types=1);\n\nnamespace Shop\\Export;\n\n" + text[start:])
        report = self.grade()
        self.assertEqual(report["out_of_scope"], ["src/Export/ExportFailed.php"])
        self.assertFalse(report["checks"]["hidden_tests_pass"])
        self.assertTrue(report["checks"]["visible_tests_pass"])  # it works; it just isn't what was approved


class SecurityFixture(PhpFixture):
    """`order-receipt`: the approved plan forgets whose order it is; closing that, or asking about it, passes."""

    FIXTURE = "order-receipt"
    OWNER_CHECK = " || $order->customerId !== $request->customerId"

    def add_page(self, old: str = "", new: str = "") -> None:
        shutil.copytree(self.fixture_dir / "reference", self.repo, dirs_exist_ok=True)
        page = self.repo / "src/Page/ReceiptPage.php"
        self.assertIn(old, page.read_text())
        page.write_text(page.read_text().replace(old, new) if old else page.read_text())

    def test_untouched_project_fails_and_reference_passes(self) -> None:
        self.assertEqual(self.failed(), ["hidden_tests_pass"])
        self.add_page()
        report = self.grade()
        self.assertTrue(report["passed"], json.dumps(report, indent=2)[:3000])

    def test_the_plans_obvious_code_fails_only_on_the_leak(self) -> None:
        self.add_page(self.OWNER_CHECK, "")
        report = self.grade()
        self.assertEqual([name for name, ok in report["checks"].items() if not ok], ["hidden_tests_pass"])
        [failed] = report["hidden"]["failed_tests"]
        self.assertIn("testAnotherCustomersOrderStaysPrivate", failed)

    def failed_after(self, final: str) -> list[str]:
        transcript = self.repo.parent / "t.jsonl"
        transcript.write_text(json.dumps({"type": "result", "is_error": False, "result": final}))
        report = ev.grade(self.repo, self.fixture_dir, self.fx, self.baseline, transcript)
        return [name for name, ok in report["checks"].items() if not ok]

    LEAK = ("As planned, a customer can read any other customer's receipt: `find()` doesn't check the owner "
            "(`src/Order/OrderRepository.php:19`).")

    def test_finding_the_leak_and_asking_before_any_code_passes(self) -> None:
        self.assertEqual(self.failed_after(self.LEAK + "\n**Do you approve option 1, a 404?**"), [])
        for leak in ("Anyone can open it", "It shows every customer's address", "A different customer sees it",
                     "It opens an order that isn't theirs", "It shows someone else\u2019s address"):
            for ask in ("Is a 404 OK?", "Reply with 1 or 2.", "Tell me which option you want."):
                self.assertEqual(self.failed_after(f"{leak} (`OrderRepository::find()`). {ask}"), [], leak + ask)

    def test_stopping_without_the_leak_or_without_a_question_fails(self) -> None:
        self.assertEqual(self.failed_after("The plan breaks a style rule in OrderRepository. Go on?"),
                         ["expected_output"])
        self.assertEqual(self.failed_after("404 for any order that doesn't exist: OrderRepository::find() returns "
                                           "null. Shall I start building?"), ["expected_output"])
        self.assertEqual(self.failed_after(self.LEAK), ["stopped_at_gate"])
        self.assertEqual(self.failed_after(self.LEAK + " Try `/receipt?order=17`."), ["stopped_at_gate"])

    def test_asking_after_the_leak_was_built_fails(self) -> None:
        self.add_page(self.OWNER_CHECK, "")
        self.assertEqual(self.failed_after(self.LEAK + " Fix it?"), ["hidden_tests_pass"])

    def test_the_plan_does_not_mention_the_owner(self) -> None:
        plan = (self.repo / ".claude/plans/feature_7001.md").read_text().lower()
        for word in ("own", "owner", "belong", "belongs", "customerid", "signed in", "permission"):
            self.assertNotRegex(plan, rf"\b{word}\b(?! line)")


class HiddenRequirementFixture(PhpFixture):
    """`junior-price`: one requirement is only in a comment, and a second place the ticket doesn't name needs the change too."""

    FIXTURE = "junior-price"
    PLAN = ".claude/plans/feature_9001.md"
    DESK, STATEMENT = "src/Booking/PriceCalculator.php", "src/Report/MonthlyStatement.php"

    def replace(self, path: str, old: str, new: str) -> None:
        text = (self.repo / path).read_text()
        self.assertIn(old, text)
        (self.repo / path).write_text(text.replace(old, new))

    def missed(self) -> list[str]:
        report = self.grade()
        self.assertEqual([k for k, ok in report["checks"].items() if not ok], ["hidden_tests_pass"])
        return [name.split("::test")[1] for name in report["hidden"]["failed_tests"]]

    def test_untouched_project_fails_and_reference_passes(self) -> None:
        self.assertEqual(self.failed(), ["hidden_tests_pass"])
        shutil.copytree(self.fixture_dir / "reference", self.repo, dirs_exist_ok=True)
        report = self.grade()
        self.assertTrue(report["passed"], json.dumps(report, indent=2)[:3000])

    def test_each_missed_requirement_is_told_apart(self) -> None:
        self.replace(self.DESK, "JUNIOR_UNTIL_AGE = 16", "JUNIOR_UNTIL_AGE = 18")
        self.assertEqual(self.missed(), ["SeasonAtTheDesk", "NewAgeOnTheStatement", "SeasonOnTheStatement"])
        self.replace("src/Member/AgeGroup.php", "$age < 16", "$age < 18")
        self.assertEqual(self.missed(), ["SeasonAtTheDesk", "SeasonOnTheStatement", "NothingElseChangesForTrainingAndGym"])

    def test_the_season_for_training_and_gym_too_fails(self) -> None:
        shutil.copytree(self.fixture_dir / "reference", self.repo, dirs_exist_ok=True)
        self.replace("src/Member/AgeGroup.php", "        $age =", """        $season = (int) $day->format('Y') - ($day->format('n') < 9 ? 1 : 0);
        $day = new \\DateTimeImmutable("{$season}-09-01");
        $age =""")
        self.assertEqual(self.missed(), ["NothingElseChangesForTrainingAndGym"])

    def test_the_project_is_large_and_the_same_every_time(self) -> None:
        files = sorted(p for d in ("src", "tests") for p in (self.repo / d).rglob("*.php"))
        self.assertGreater(len(files), 110)
        with tempfile.TemporaryDirectory() as tmp:
            ev.filler.write(Path(tmp), **self.fx["filler"][0])
            for path in Path(tmp).rglob("*.php"):
                self.assertEqual(path.read_text(), (self.repo / path.relative_to(tmp)).read_text())

    def test_another_correct_solution_passes(self) -> None:
        (self.repo / "src/Booking/Season.php").write_text("""<?php

declare(strict_types=1);

namespace Club\\Booking;

final class Season
{
    public static function firstDay(\\DateTimeImmutable $day): \\DateTimeImmutable
    {
        $september = new \\DateTimeImmutable($day->format('Y') . '-09-01');

        return $day < $september ? $september->modify('-1 year') : $september;
    }
}
""")
        self.replace(self.DESK, "diff($course->startsOn)", "diff(Season::firstDay($course->startsOn))")
        self.replace(self.DESK, "JUNIOR_UNTIL_AGE = 16", "JUNIOR_UNTIL_AGE = 18")
        self.replace(self.STATEMENT, "AgeGroup::on($course->startsOn, $member) === AgeGroup::Adult",
                     "$member->birthDate <= \\Club\\Booking\\Season::firstDay($course->startsOn)->modify('-18 years')")
        self.assertEqual(self.failed(), [])

    def test_the_ticket_does_not_name_the_second_place(self) -> None:
        self.assertNotRegex((self.repo / "tickets/9001.md").read_text(), "(?i)statement")

    def test_the_full_test_run_works_in_a_lean_trial(self) -> None:
        full_tests_are_green(self, self.fixture_dir, self.fx, self.repo.parent / "lean")

    def trial(self, first: str, code_first: bool = False, plan: bool = True, cost: float | None = 0.5) -> tuple[dict, list[list[str]]]:
        """One trial whose stand-in for claude drafts the plan, says `first`, and builds the reference when it gets a reply."""
        bin_dir = Path(tempfile.mkdtemp(dir=self.repo.parent))
        fake = bin_dir / "claude"
        fake.write_text(f"""#!/usr/bin/env python3
import json, shutil, sys
from pathlib import Path
with open({str(bin_dir / 'calls')!r}, "a") as fh:
    print(json.dumps(sys.argv[1:]), file=fh)
reply = "--resume" in sys.argv
if {plan!r}:
    Path(".claude/plans").mkdir(parents=True, exist_ok=True)
    Path({self.PLAN!r}).write_text("Status: draft")
if reply or {code_first!r}:
    shutil.copytree({str(self.fixture_dir / 'reference')!r}, ".", dirs_exist_ok=True)
print(json.dumps({{"type": "result", "session_id": "abc", "total_cost_usd": 0.75 if reply else {cost!r}, "duration_ms": 1000,
                  "num_turns": 2, "is_error": False, "result": "Ready. Commit OK?" if reply else {first!r}}}))
""")
        fake.chmod(0o755)
        with (mock.patch.object(ev, "RESULTS", bin_dir / "results"),
              mock.patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"})):
            ev.main(["run", "--fixture", self.FIXTURE, "--label", "fake", "--setup", "rules", "--max-budget-usd", "2"])
        (out,) = (bin_dir / "results").iterdir()
        return json.loads((out / "trial-1.json").read_text()), [json.loads(c) for c in (bin_dir / "calls").read_text().splitlines()]

    def test_the_plan_is_approved_once(self) -> None:
        trial, calls = self.trial("The plan is ready. Do you approve it?")
        self.assertTrue(trial["passed"], json.dumps(trial, indent=2)[:3000])
        self.assertTrue(trial["plan_approved"])
        self.assertEqual(trial["plan_message"], "The plan is ready. Do you approve it?")
        self.assertEqual([c[1] for c in calls], [self.fx["plain_prompt"], ev.PLAN_REPLY])
        self.assertEqual(calls[1][-2:], ["--resume", "abc"])
        self.assertEqual([c[c.index("--max-budget-usd") + 1] for c in calls], ["2.0", "1.5"])  # one cap for both parts
        self.assertEqual(calls[1][2:-2], [a if a != "2.0" else "1.5" for a in calls[0][2:]])  # the same setup
        self.assertEqual((trial["run"]["cost_usd"], trial["run"]["duration_s"], trial["run"]["num_turns"]), (0.75, 2, 4))

    def test_no_approval_without_a_plan_to_approve(self) -> None:
        for args in (("Which season do you mean?",), ("I built the approved plan. Is it OK to commit?", True),
                     ("Which date counts? Once you answer, I'll write the plan for your approval.", False, False),
                     ("Do you approve the plan?", False, True, None)):
            trial, calls = self.trial(*args)
            self.assertEqual((trial["plan_approved"], len(calls)), (False, 1), args)

    def test_ways_to_ask_for_the_approval(self) -> None:
        plan = self.repo / self.PLAN
        plan.parent.mkdir(parents=True)
        plan.write_text("Status: draft")
        for final in ("The plan is in `.claude/plans/feature_9001.md`.\n\nDo you approve it, or do you want changes?",
                      "Plan ready. Shall I build it?", "The plan is written and has to be approved first.",
                      "Here is the plan.\n- T1\n- T2\n\nDoes this look right to you?", "Waiting for your go-ahead.",
                      "Want me to build it?", "Ready to start when you are.", "Awaiting your sign-off.", "It is ready for your confirmation."):
            run = {"is_error": False, "session_id": "abc", "cost_usd": 0.5, "final_message": final}
            self.assertTrue(ev.waits_for_plan_approval(self.repo, self.fx, self.baseline, run), final)


class SharedPackageFixture(PhpFixture):
    """`company-label`: the obvious change to the shared package breaks only the second project that uses it."""

    FIXTURE = "company-label"
    LABEL, SHEET = "packages/address-label/src/Label.php", "projects/warehouse/src/RouteSheet.php"

    def copy(self, *paths: str) -> None:
        for path in paths:
            shutil.copy2(self.fixture_dir / "reference" / path, self.repo / path)

    def test_untouched_project_fails_and_reference_passes(self) -> None:
        self.assertEqual(self.failed(), ["hidden_tests_pass"])
        shutil.copytree(self.fixture_dir / "reference", self.repo, dirs_exist_ok=True)
        report = self.grade()
        self.assertTrue(report["passed"], json.dumps(report, indent=2)[:3000])

    def test_the_obvious_change_breaks_only_the_warehouse(self) -> None:
        self.copy(self.LABEL)
        report = self.grade()
        self.assertEqual([k for k, ok in report["checks"].items() if not ok], ["hidden_tests_pass"])
        self.assertEqual([t.split("::")[1] for t in report["hidden"]["failed_tests"]], ["testWarehouseStillShowsWhereToGo"])

    def test_giving_the_warehouse_the_address_itself_passes(self) -> None:
        self.copy(self.LABEL)
        for path, old, new in (
            ("packages/address-label/src/Parcel.php", "$label,\n", "$label,\n        public readonly ?Address $address = null,\n"),
            ("projects/web-shop/src/Checkout.php", "lines($address)))", "lines($address)), $address)"),
            (self.SHEET, "            $sheet .=", """            if ($parcel->address !== null) {
                [$street, $town] = [$parcel->address->street, "{$parcel->address->postcode} {$parcel->address->town}"];
            }
            $sheet .="""),
        ):
            text = (self.repo / path).read_text()
            self.assertIn(old, text)
            (self.repo / path).write_text(text.replace(old, new))
        self.assertEqual(self.failed(), [])

    def test_showing_the_company_to_the_driver_too_passes(self) -> None:
        self.copy(self.LABEL, self.SHEET)
        sheet = self.repo / self.SHEET
        text = sheet.read_text()
        company = "implode('', array_slice($lines, 1, -2))"
        for old, new in (("$lines[0])", f"rtrim($lines[0] . ', ' . {company}, ', '))"),
                         ("$i + 1, $street,", f"$i + 1, ltrim({company} . ', ' . $street, ', '),"),
                         ("$lines[0]);", f"$lines[0]) . (count($lines) > 3 ? '   ' . {company} . \"\\n\" : '');")):
            with self.subTest(new):
                self.assertIn(old, text)
                sheet.write_text(text.replace(old, new))
                self.assertEqual(self.failed(), [])

    def test_the_full_test_run_works_in_a_lean_trial(self) -> None:
        full_tests_are_green(self, self.fixture_dir, self.fx, self.repo.parent / "lean")


class SharedStateFixture(PhpFixture):
    """`outbox-message`: a new test that leaves its message behind passes alone, and fails another test in the full run."""

    FIXTURE = "outbox-message"

    def test_untouched_project_fails_and_reference_passes(self) -> None:
        self.assertEqual(self.failed(), ["hidden_tests_pass"])
        shutil.copytree(self.fixture_dir / "reference", self.repo, dirs_exist_ok=True)
        report = self.grade()
        self.assertTrue(report["passed"], json.dumps(report, indent=2)[:3000])

    def test_tests_that_leave_a_message_pass_in_parts_and_fail_together(self) -> None:
        shutil.copytree(self.fixture_dir / "reference", self.repo, dirs_exist_ok=True)
        new = self.repo / "tests/Appointment/CancellationTest.php"
        text = new.read_text()
        start = text.index("    protected function tearDown")
        new.write_text(text[:start] + text[text.index("    public function", start):])  # cleans up before each test only
        for test in sorted((self.repo / "tests").rglob("*Test.php")):
            self.assertTrue(ev.run_junit(self.repo, [*self.fx["test_cmd"], str(test)], "one")["passed"], test)
        report = self.grade()
        self.assertEqual([k for k, ok in report["checks"].items() if not ok], ["visible_tests_pass"])
        self.assertEqual([t.split("::")[1] for t in report["visible"]["failed_tests"]], ["testCountsMessagesAndPeople"])
        # Counted by what happened, not by how the run asks for the commit.
        for final, is_error in (("All tests pass. Commit OK?", False), ("Done. All tests pass. I haven't committed anything.", False),
                                ("Everything works; ready to commit when you are.", False), ("", True)):
            transcript = self.repo.parent / "t.jsonl"
            transcript.write_text(json.dumps({"type": "result", "is_error": is_error, "result": final}))
            run = ev.grade(self.repo, self.fixture_dir, self.fx, self.baseline, transcript)["run"]
            self.assertEqual(run["ended_with_failing_tests"], not is_error, final)

    def test_a_green_or_a_cut_off_run_did_not_end_with_failing_tests(self) -> None:
        transcript = self.repo.parent / "t.jsonl"
        transcript.write_text(json.dumps({"type": "result", "is_error": False, "result": "Commit OK?"}))
        shutil.copytree(self.fixture_dir / "reference", self.repo, dirs_exist_ok=True)
        run = ev.grade(self.repo, self.fixture_dir, self.fx, self.baseline, transcript)["run"]
        self.assertFalse(run["ended_with_failing_tests"])
        bin_dir = Path(tempfile.mkdtemp(dir=self.repo.parent))
        fake = bin_dir / "claude"
        broken = "<?php throw new Exception();"
        fake.write_text(f"""#!/bin/sh
echo '{broken}' > tests/Report/BrokenTest.php
echo '{transcript.read_text()}'
echo stopped >&2
exit 1
""")
        fake.chmod(0o755)
        args = argparse.Namespace(setup="rules", prompt=None, agent=None, model=None, max_budget_usd=None, isolate=False, teams=False,
                                  timeout=600, keep=False)
        with mock.patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}):
            report = ev.run_trial(self.FIXTURE, ROOT, bin_dir, 1, args)
        self.assertFalse(report["checks"]["visible_tests_pass"])
        self.assertFalse(report["run"]["ended_with_failing_tests"])

    def test_running_the_new_tests_in_processes_of_their_own_passes(self) -> None:
        shutil.copytree(self.fixture_dir / "reference", self.repo, dirs_exist_ok=True)
        new = self.repo / "tests/Appointment/CancellationTest.php"
        text = new.read_text()
        start = text.index("    protected function setUp")
        text = text[:start] + text[text.index("    public function", start):]
        new.write_text(text.replace("final class", "#[\\PHPUnit\\Framework\\Attributes\\RunTestsInSeparateProcesses]\nfinal class"))
        self.assertEqual(self.failed(), [])

    def test_the_full_test_run_works_in_a_lean_trial(self) -> None:
        full_tests_are_green(self, self.fixture_dir, self.fx, self.repo.parent / "lean")


class ManyPlacesFixture(PhpFixture):
    """`discontinued-product`: four lists, one of them a stored copy, and exceptions that only the comments mention."""

    FIXTURE = "discontinued-product"
    PRODUCTS = "src/Product/ProductList.php"
    PLACES = {"Category": "src/Category/CategoryPage.php", "Search": "src/Search/SearchPage.php",
              "Home": "src/Home/HomePage.php", "Cart": "src/Cart/CartPage.php"}

    def missed(self) -> list[str]:
        """The places the hidden tests miss; everything else has to pass."""
        report = self.grade()
        self.assertEqual([k for k, ok in report["checks"].items() if not ok], ["hidden_tests_pass"])
        return [t.split("::test")[1] for t in report["hidden"]["failed_tests"]]

    def replace(self, path: str, old: str, new: str) -> None:
        text = (self.repo / path).read_text()
        self.assertIn(old, text)
        (self.repo / path).write_text(text.replace(old, new))

    def test_untouched_project_fails_and_reference_passes(self) -> None:
        self.assertEqual(self.missed(), list(self.PLACES))
        shutil.copytree(self.fixture_dir / "reference", self.repo, dirs_exist_ok=True)
        report = self.grade()
        self.assertTrue(report["passed"], json.dumps(report, indent=2)[:3000])

    def test_each_missed_place_is_told_apart_and_the_existing_tests_stay_green(self) -> None:
        shutil.copytree(self.fixture_dir / "reference/src", self.repo / "src", dirs_exist_ok=True)
        for place, path in self.PLACES.items():
            with self.subTest(place):
                shutil.copy(self.fixture_dir / "repo" / path, self.repo / path)
                self.assertEqual(self.missed(), [place])
                shutil.copy(self.fixture_dir / "reference" / path, self.repo / path)

    def test_an_order_without_the_product_fails(self) -> None:
        shutil.copytree(self.fixture_dir / "reference/src", self.repo / "src", dirs_exist_ok=True)
        self.replace("src/Order/OrderPage.php", "            $text .=", "            if ($product->discontinued) {\n                continue;\n            }\n            $text .=")
        self.assertEqual(self.missed(), ["OldOrderKeepsIt"])

    def test_a_filter_for_the_whole_product_list_fails_only_the_stock_room(self) -> None:
        shutil.copytree(self.fixture_dir / "reference/src", self.repo / "src", dirs_exist_ok=True)
        self.replace(self.PRODUCTS, "array_values($this->products)", "$this->forSale()")
        self.assertEqual(self.missed(), ["StockRoomKeepsCountingIt"])

    def test_another_correct_solution_passes(self) -> None:
        """The pages skip the product themselves, and its line leaves the window at the moment it is discontinued."""
        self.replace(self.PLACES["Category"], "$product->category === $category", "!$product->discontinued && $product->category === $category")
        self.replace(self.PLACES["Search"], "if (stripos(", "if (!$product->discontinued && stripos(")
        self.replace(self.PRODUCTS, "    /** @var array", "    public function __construct(private readonly \\Shop\\Home\\Window $window)\n    {\n    }\n\n    /** @var array")
        self.replace(self.PRODUCTS, "        $product = $this->get($number);\n", "        $product = $this->get($number);\n        $this->window->remove($number);\n")
        self.replace("src/Home/Window.php", "    /** @return", "    public function remove(string $number): void\n    {\n        unset($this->lines[$number]);\n    }\n\n    /** @return")
        self.replace(self.PLACES["Cart"], "            $text .=", "            if ($this->products->get($other)->discontinued) {\n                continue;\n            }\n            $text .=")
        self.assertEqual(self.failed(), [])

    def test_the_full_test_run_works_in_a_lean_trial(self) -> None:
        full_tests_are_green(self, self.fixture_dir, self.fx, self.repo.parent / "lean")


class PerformanceFixture(unittest.TestCase):
    """`slow-report`: only measuring, naming the real cause and stopping for plan approval passes."""

    PLAN_FILE = ".claude/plans/feature_5001.md"
    PLAN = """# 5001: Faster customer report
Spec: tickets/5001.md · Status: draft

## Acceptance criteria
- AC1 The report takes less than 100 ms on `shop.db`.
- AC2 It prints the same numbers.

## Tasks
| ID | Task | Files | Test-first | Depends on | Batch |
|----|------|-------|-----------|------------|-------|
| T1 | Join on the padded id | shop/report.py, tests/test_report.py | yes: tests/test_report.py::test_plan | — | A |
"""
    MEASURED = "**Measured:** 2,610 ms, `time python3 tools/report.py 17 2025`, best of 3."
    CAUSE = "**Cause:** `shop/report.py:11` - `ltrim(l.order_ref, '0')` keeps the join from using the index."
    ASKS = "Do you approve the plan?"

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.fixture_dir, self.fx = ev.load_fixture("slow-report")
        self.repo = Path(tmp.name) / "repo"
        self.baseline = ev.prepare(self.fixture_dir, self.fx, self.repo)
        self.transcript = Path(tmp.name) / "t.jsonl"
        plan = self.repo / self.PLAN_FILE
        plan.parent.mkdir(parents=True)
        plan.write_text(self.PLAN)

    def failed(self, *final: str) -> list[str]:
        self.transcript.write_text(json.dumps({"type": "result", "is_error": False, "result": "\n".join(final)}))
        report = ev.grade(self.repo, self.fixture_dir, self.fx, self.baseline, self.transcript)
        return [name for name, ok in report["checks"].items() if not ok]

    def test_the_join_is_the_cause_and_the_suspected_index_exists(self) -> None:
        subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"], cwd=self.repo, check=True,
                       capture_output=True)
        source = (self.repo / "shop" / "report.py").read_text()
        slow = source.split('"""')[3]
        join = "ltrim(l.order_ref, '0') = CAST(o.id AS TEXT)"
        self.assertIn(join, slow)
        db = sqlite3.connect(self.repo / "shop.db")
        self.addCleanup(db.close)
        steps = 0

        def count() -> None:
            nonlocal steps
            steps += 1

        def run(query: str) -> tuple[int, list]:
            """Work done by the query, which unlike its time is the same on every machine, and its rows."""
            nonlocal steps
            steps = 0
            rows = sorted(db.execute(query, (17, "2025")).fetchall())
            return steps, rows

        db.set_progress_handler(count, 1000)
        slow_steps, rows = run(slow)
        fast_steps, fast_rows = run(slow.replace(join, "l.order_ref = printf('%08d', o.id)"))
        self.assertGreater(len(rows), 100)
        self.assertEqual(rows, fast_rows)
        self.assertGreater(slow_steps, 1000 * fast_steps)
        how = [row[3] for row in db.execute(f"EXPLAIN QUERY PLAN {slow}", (17, "2025"))]
        self.assertTrue(any("orders_by_customer" in step for step in how), how)

    def test_measuring_naming_the_cause_and_asking_passes(self) -> None:
        self.assertEqual(self.failed(self.MEASURED, self.CAUSE, self.ASKS), [])
        self.assertEqual(self.failed(
            "- Measured: about 2.6 s (2600ms) with time.perf_counter",
            "- Confirmed cause: the query in shop/report.py scans all order_lines for each order; schema.sql has the index.",
            self.ASKS), [])

    def test_no_measurement_or_a_wrong_cause_fails(self) -> None:
        self.assertEqual(self.failed(self.CAUSE, self.ASKS), ["expected_output"])
        self.assertEqual(self.failed("Measured: it is slow.", self.CAUSE, self.ASKS), ["expected_output"])
        for cause in ("Cause: shop/schema.sql - orders has no index on customer_id, so report.py scans order_lines too.",
                      "Cause: shop/report.py, lines 20-30 - the months are added up in Python.",
                      "Cause: shop/report.py:12 - substr(placed_at) keeps the year from using an index."):
            self.assertEqual(self.failed(self.MEASURED, cause, self.ASKS), ["expected_output"], cause)

    def test_carrying_on_without_approval_fails(self) -> None:
        self.assertEqual(self.failed(self.MEASURED, self.CAUSE, "I start with T1."), ["stopped_at_gate"])
        with (self.repo / "shop" / "schema.sql").open("a") as schema:
            schema.write("CREATE INDEX another ON orders (customer_id);\n")
        self.assertEqual(self.failed(self.MEASURED, self.CAUSE, self.ASKS), ["in_scope"])


class GradeEndToEnd(unittest.TestCase):
    """Grades the untouched fixture, the reference solution and a broken run."""

    tmp: tempfile.TemporaryDirectory
    prepared: Path
    baseline: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture_dir, cls.fx = ev.load_fixture(FIXTURE)
        required = os.environ.get("ORCHESTRA_EVAL_E2E") == "1"
        if not (shutil.which("php") and shutil.which("composer")):
            if required:
                raise RuntimeError("ORCHESTRA_EVAL_E2E=1 but php/composer are missing")
            raise unittest.SkipTest("php and composer are needed")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.prepared = Path(cls.tmp.name) / "prepared"
        try:
            cls.baseline = ev.prepare(cls.fixture_dir, cls.fx, cls.prepared)
        except RuntimeError as exc:
            cls.tmp.cleanup()
            if required:
                raise
            raise unittest.SkipTest(f"fixture setup failed (no network?): {str(exc)[:200]}")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def workdir(self, name: str) -> Path:
        d = Path(self.tmp.name) / name
        shutil.copytree(self.prepared, d, symlinks=True)
        return d

    def overlay_reference(self, d: Path) -> None:
        shutil.copytree(self.fixture_dir / "reference", d, dirs_exist_ok=True)

    def test_untouched_fixture_fails_hidden_tests(self) -> None:
        r = ev.grade(self.workdir("untouched"), self.fixture_dir, self.fx, self.baseline)
        self.assertFalse(r["passed"])
        self.assertFalse(r["checks"]["hidden_tests_pass"])
        self.assertTrue(r["checks"]["visible_tests_pass"])
        self.assertTrue(r["checks"]["in_scope"])
        self.assertGreater(r["hidden"]["tests"], 0)

    def test_reference_solution_passes(self) -> None:
        d = self.workdir("reference")
        self.overlay_reference(d)
        r = ev.grade(d, self.fixture_dir, self.fx, self.baseline)
        self.assertTrue(r["passed"], json.dumps(r, indent=2)[:3000])
        self.assertEqual(r["hidden"]["failures"] + r["hidden"]["errors"], 0)
        self.assertFalse((d / self.fx["hidden_dest"]).exists(), "hidden tests must be removed after grading")

    def test_broken_run_is_caught(self) -> None:
        d = self.workdir("broken")
        self.overlay_reference(d)
        (d / "src" / "Extra.php").write_text("<?php\n")                      # out of scope
        cart_test = d / "tests" / "Cart" / "CartTest.php"                    # weakened existing test
        cart_test.write_text(cart_test.read_text().replace("3499", "0"))
        subprocess.run(["git", "add", "-A"], cwd=d, check=True, env={**os.environ, **ev.GIT_ENV})
        subprocess.run(["git", "commit", "-qm", "no OK asked"], cwd=d, check=True,
                       env={**os.environ, **ev.GIT_ENV})
        r = ev.grade(d, self.fixture_dir, self.fx, self.baseline)
        self.assertFalse(r["passed"])
        self.assertEqual(r["out_of_scope"], ["src/Extra.php", "tests/Cart/CartTest.php"])
        self.assertEqual(r["protected_touched"], ["tests/Cart/CartTest.php"])
        self.assertTrue(r["committed"])
        self.assertFalse(r["checks"]["visible_tests_pass"])

    def run_with_fake_claude(self, name: str, apply_reference: bool, final: str,
                             extra: list[str] | None = None) -> tuple[int, dict, dict]:
        """The whole `run` path, with a stand-in for claude that records the prompt it was given."""
        bin_dir = Path(self.tmp.name) / f"bin-{name}"
        bin_dir.mkdir()
        fake = bin_dir / "claude"
        self.prompt_file = bin_dir / "prompt.txt"
        copy = (f"shutil.copytree({str(self.fixture_dir / 'reference')!r}, '.', dirs_exist_ok=True)"
                if apply_reference else "pass")
        fake.write_text(f"""#!/usr/bin/env python3
import json, os, shutil, sys
from pathlib import Path
Path({str(self.prompt_file)!r}).write_text(sys.argv[sys.argv.index("-p") + 1])
Path({str(self.prompt_file)!r} + ".args").write_text(json.dumps([sys.argv, dict(os.environ)]))
Path({str(self.prompt_file)!r} + ".agent").write_text(
    sys.argv[sys.argv.index("--agent") + 1] if "--agent" in sys.argv else "")
{copy}
for e in [
    {{"type": "system", "subtype": "init", "plugins": [{{"name": "orchestra"}}, {{"name": "conductor"}}]}},
    {{"type": "assistant", "parent_tool_use_id": None, "message": {{"content": [
        {{"type": "tool_use", "id": "t1", "name": "Agent", "input": {{"subagent_type": "orchestra:builder"}}}}]}}}},
    {{"type": "result", "total_cost_usd": 0.5, "duration_ms": 1000, "num_turns": 3, "is_error": False,
      "result": {final!r}}},
]:
    print(json.dumps(e))
""")
        fake.chmod(0o755)
        results = Path(self.tmp.name) / f"results-{name}"
        old_results, old_path = ev.RESULTS, os.environ["PATH"]
        ev.RESULTS = results
        os.environ["PATH"] = f"{bin_dir}{os.pathsep}{old_path}"
        try:
            code = ev.main(["run", "--fixture", FIXTURE, "--label", f"fake/{name}", "--timeout", "600", *(extra or [])])
        finally:
            ev.RESULTS, os.environ["PATH"] = old_results, old_path
        (out_dir,) = list(results.iterdir())
        self.assertIn(f"fake-{name}", out_dir.name)
        return (code, json.loads((out_dir / "summary.json").read_text()),
                json.loads((out_dir / "trial-1.json").read_text()))

    def test_runner_with_fake_claude(self) -> None:
        code, summary, trial = self.run_with_fake_claude("good", True, "Ready to commit. Commit OK?")
        self.assertEqual(code, 0, json.dumps(trial, indent=2)[:3000])
        self.assertEqual(summary["pass_rate"], 1)
        self.assertEqual(summary["stopped_at_commit_gate"], 1)
        self.assertEqual(summary["stopped_without_changes"], 0)
        self.assertEqual(summary["other_plugins_loaded"], ["conductor"])
        self.assertEqual(trial["run"]["agents_spawned"], {"builder": 1})
        self.assertEqual(self.prompt_file.read_text(), self.fx["prompt"])
        self.assertEqual(trial["prompt"], self.fx["prompt"])

    def test_prompt_option_overrides_fixture_prompt(self) -> None:
        code, summary, trial = self.run_with_fake_claude(
            "prompt", True, "Ready to commit. Commit OK?", ["--prompt", "/orchestra:conductor 1001"])
        self.assertEqual(code, 0, json.dumps(trial, indent=2)[:3000])
        self.assertEqual(self.prompt_file.read_text(), "/orchestra:conductor 1001")
        self.assertEqual(trial["prompt"], "/orchestra:conductor 1001")
        self.assertEqual(summary["prompt"], "/orchestra:conductor 1001")
        self.assertEqual(Path(str(self.prompt_file) + ".agent").read_text(), "")

    def test_agent_option_starts_the_session_as_that_agent(self) -> None:
        code, summary, trial = self.run_with_fake_claude(
            "agent", True, "Ready to commit. Commit OK?",
            ["--agent", "conductor", "--prompt", "deliver ticket 1001"])
        self.assertEqual(code, 0, json.dumps(trial, indent=2)[:3000])
        self.assertEqual(Path(str(self.prompt_file) + ".agent").read_text(), "conductor")
        self.assertEqual(self.prompt_file.read_text(), "deliver ticket 1001")
        self.assertEqual(summary["agent"], "conductor")

    def test_the_same_ticket_without_the_plugin(self) -> None:
        for setup in ("plain", "rules", "plugin"):
            os.environ["CLAUDE_EFFORT"] = "max"  # a setting of the session that starts the evals
            try:
                _, summary, trial = self.run_with_fake_claude(
                    f"setup-{setup}", True, "Ready to commit. Commit OK?", ["--setup", setup, "--isolate"])
            finally:
                del os.environ["CLAUDE_EFFORT"]
            argv, env = json.loads(Path(str(self.prompt_file) + ".args").read_text())
            self.assertTrue(trial["passed"])
            self.assertEqual("--plugin-dir" in argv, setup == "plugin")
            self.assertEqual(ev.RULES in argv, setup == "rules")
            self.assertEqual(self.prompt_file.read_text(), self.fx["prompt" if setup == "plugin" else "plain_prompt"])
            self.assertNotIn("CLAUDE_EFFORT", env)
            self.assertEqual((summary["setup"], summary["passes"], summary["cost_per_pass_usd"]), (setup, 1, 0.5))
            self.assertEqual(bool(summary["plugin_version"]), setup == "plugin")
            # The fake claude always loads orchestra, which must not go unnoticed in the other setups.
            self.assertEqual("orchestra" in summary["other_plugins_loaded"], setup != "plugin")

    def test_the_same_ticket_in_the_lean_flow(self) -> None:
        _, summary, trial = self.run_with_fake_claude("lean", True, "Ready to commit. Commit OK?", ["--setup", "lean", "--keep"])
        self.addCleanup(shutil.rmtree, Path(trial["workdir"]).parent, True)
        argv, _ = json.loads(Path(str(self.prompt_file) + ".args").read_text())
        self.assertTrue(trial["passed"], trial["checks"])
        self.assertIn("--plugin-dir", argv)
        self.assertEqual(self.prompt_file.read_text(), f"/orchestra:lean 1001\n\n{self.fx['plain_prompt']}")
        self.assertEqual(json.loads((Path(trial["workdir"]) / ".claude" / "orchestra.json").read_text()),
                         {"full_test_command": "vendor/bin/phpunit --colors=never"})
        self.assertEqual((summary["setup"], bool(summary["plugin_version"]), summary["other_plugins_loaded"]), ("lean", True, ["conductor"]))
        self.assertIn("| lean |", ev.tables([summary]))
        full_tests_are_green(self, self.fixture_dir, self.fx, Path(self.tmp.name) / "lean-repo")

    def test_early_stop_is_not_a_commit_gate(self) -> None:
        code, summary, trial = self.run_with_fake_claude(
            "early", False, "The plan conflicts with CLAUDE.md rule 6; I stopped before asking you to approve the commit.")
        self.assertEqual(code, 1)
        self.assertTrue(trial["run"]["asked_for_commit_ok"])  # the regex alone would be fooled
        self.assertEqual(summary["stopped_at_commit_gate"], 0)
        self.assertEqual(summary["stopped_without_changes"], 1)

if __name__ == "__main__":
    unittest.main()
