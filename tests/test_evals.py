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
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("orchestra_eval", ROOT / "evals" / "orchestra_eval.py")
ev = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(ev)

FIXTURE = "junior-price"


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
                {"name": "one", "path": "/x"}, {"name": "two", "path": "/y"}]},
            {"type": "assistant", "parent_tool_use_id": None, "message": {"content": [
                {"type": "tool_use", "id": "t1", "name": "Agent",
                 "input": {"subagent_type": "Explore", "prompt": "look"}}]}},
            {"type": "system", "subtype": "permission_denied", "tool_name": "Write",
             "message": "Claude requested permissions to edit .claude/x which is a sensitive file."},
            {"type": "result", "total_cost_usd": 1.25, "duration_ms": 61000, "num_turns": 9,
             "is_error": False, "result": "All green. Commit OK? Here is the diff stat and message."},
        ]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.jsonl"
            p.write_text("\n".join(json.dumps(e) for e in events) + "\nnot json\n")
            m = ev.transcript_metrics(p)
        self.assertEqual(m["agents_spawned"], {"Explore": 1})
        self.assertEqual(m["permission_denials"], 1)
        self.assertTrue(m["asked_for_commit_ok"])
        self.assertEqual(m["plugins_loaded"], ["one", "two"])
        self.assertEqual((m["cost_usd"], m["duration_s"], m["num_turns"]), (1.25, 61.0, 9))

    def test_one_result_for_each_turn(self) -> None:
        events = [
            {"type": "result", "total_cost_usd": 0.5, "duration_ms": 20000, "num_turns": 4,
             "is_error": False, "result": "Waiting on the other agent."},
            {"type": "result", "total_cost_usd": 0.75, "duration_ms": 5000, "num_turns": 2,
             "is_error": False, "result": "Docs done. Commit OK?"},
        ]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.jsonl"
            p.write_text("\n".join(json.dumps(e) for e in events) + "\n")
            m = ev.transcript_metrics(p)
        self.assertEqual((m["cost_usd"], m["duration_s"], m["num_turns"]), (0.75, 25.0, 6))
        self.assertTrue(m["asked_for_commit_ok"])

    def test_safe_label(self) -> None:
        self.assertEqual(ev.safe_label("feat/evals"), "feat-evals")
        self.assertEqual(ev.safe_label(""), "run")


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


class Comparison(unittest.TestCase):
    def test_every_fixture_can_run_without_the_plugin(self) -> None:
        for path in sorted(ev.FIXTURES.iterdir()):
            prompt = ev.load_fixture(path.name)[1]["plain_prompt"]
            self.assertNotRegex(prompt, "(?i)orchestra|conductor", path.name)

    def test_plain_prompts_ask_for_no_file_outside_the_scope(self) -> None:
        for path in sorted(ev.FIXTURES.iterdir()):
            fx = ev.load_fixture(path.name)[1]
            for plan in re.findall(r"\.claude/plans/\w+\.md", fx["plain_prompt"]):
                self.assertTrue(ev.glob_match(plan, fx["allowed_paths"]), f"{path.name}: {plan}")

    def test_table_skips_unfinished_and_older_runs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("new", "older", "unfinished"):
                (Path(tmp) / name).mkdir()
            new = {"fixture": "a", "setup": "plain", "date": "2026-12-29", "model": None,
                   **ev.summarize([{"passed": True, "checks": {}, "run": {"model": "seen-model"}}])}
            (Path(tmp) / "new" / "summary.json").write_text(json.dumps(new))
            (Path(tmp) / "older" / "summary.json").write_text(json.dumps({"fixture": "a", "setup": "plugin", "trials": 1}))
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
            return {"fixture": "a", "setup": setup, "date": "2026-12-29", "model": "opus", **ev.summarize(reports)}

        text = ev.tables([summary("plain", False, False), summary("rules", True, False)])
        self.assertIn("| a | rules | 1/2 | 2.0 | 4.0 | 60 | 2.1 | opus | 2026-12-29 |", text)
        self.assertIn("| a | plain | 0/2 | 2.0 | – | 60 | 2.1 | opus | 2026-12-29 |", text)
        self.assertIn("| a | rules | 50% | 100% |", text)
        self.assertLess(text.index("| rules |"), text.index("| plain |"))

    def test_built_in_plugins_are_not_other_plugins(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.jsonl"
            path.write_text(json.dumps({"type": "system", "subtype": "init", "model": "m", "claude_code_version": "2.1", "plugins": [
                {"name": "cc-plugin-flag", "path": "builtin"}, {"name": "other", "path": "/x"}]}))
            run = ev.transcript_metrics(path)
        self.assertEqual((run["plugins_loaded"], run["model"], run["claude_code_version"]), (["other"], "m", "2.1"))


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
        args = argparse.Namespace(setup="rules", model=None, max_budget_usd=None, isolate=False, timeout=600, keep=False)
        with mock.patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}):
            report = ev.run_trial(self.FIXTURE, bin_dir, 1, args)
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
        (d / "Extra.php").write_text("<?php\n")                              # out of scope
        desk_test = d / "tests" / "Booking" / "BookingDeskTest.php"          # weakened existing test
        desk_test.write_text(desk_test.read_text().replace("45.01", "0"))
        subprocess.run(["git", "add", "-A"], cwd=d, check=True, env={**os.environ, **ev.GIT_ENV})
        subprocess.run(["git", "commit", "-qm", "no OK asked"], cwd=d, check=True,
                       env={**os.environ, **ev.GIT_ENV})
        r = ev.grade(d, self.fixture_dir, self.fx, self.baseline)
        self.assertFalse(r["passed"])
        self.assertEqual(r["out_of_scope"], ["Extra.php"])
        self.assertEqual(r["protected_touched"], ["tests/Booking/BookingDeskTest.php"])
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
{copy}
for e in [
    {{"type": "system", "subtype": "init", "plugins": [{{"name": "other"}}]}},
    {{"type": "assistant", "parent_tool_use_id": None, "message": {{"content": [
        {{"type": "tool_use", "id": "t1", "name": "Agent", "input": {{"subagent_type": "Explore"}}}}]}}}},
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
        self.assertEqual(summary["other_plugins_loaded"], ["other"])
        self.assertEqual(trial["run"]["agents_spawned"], {"Explore": 1})
        self.assertEqual(self.prompt_file.read_text(), self.fx["plain_prompt"])
        self.assertEqual(trial["prompt"], self.fx["plain_prompt"])

    def test_the_same_ticket_in_each_setup(self) -> None:
        for setup in ev.SETUPS:
            os.environ["CLAUDE_EFFORT"] = "max"  # a setting of the session that starts the evals
            try:
                _, summary, trial = self.run_with_fake_claude(
                    f"setup-{setup}", True, "Ready to commit. Commit OK?", ["--setup", setup, "--isolate"])
            finally:
                del os.environ["CLAUDE_EFFORT"]
            argv, env = json.loads(Path(str(self.prompt_file) + ".args").read_text())
            self.assertTrue(trial["passed"])
            self.assertNotIn("--plugin-dir", argv)
            self.assertEqual(ev.RULES in argv, setup == "rules")
            self.assertEqual(self.prompt_file.read_text(), self.fx["plain_prompt"])
            self.assertNotIn("CLAUDE_EFFORT", env)
            self.assertEqual((summary["setup"], summary["passes"], summary["cost_per_pass_usd"]), (setup, 1, 0.5))

    def test_early_stop_is_not_a_commit_gate(self) -> None:
        code, summary, trial = self.run_with_fake_claude(
            "early", False, "The plan conflicts with CLAUDE.md rule 6; I stopped before asking you to approve the commit.")
        self.assertEqual(code, 1)
        self.assertTrue(trial["run"]["asked_for_commit_ok"])  # the regex alone would be fooled
        self.assertEqual(summary["stopped_at_commit_gate"], 0)
        self.assertEqual(summary["stopped_without_changes"], 1)


if __name__ == "__main__":
    unittest.main()
