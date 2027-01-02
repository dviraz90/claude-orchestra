"""Tests for the grader of evals/review_trial. Nothing here starts Claude. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TRIAL = Path(__file__).resolve().parent.parent / "evals" / "review_trial"
sys.path.insert(0, str(TRIAL))
from cases import CASES  # noqa: E402

NAMED = {"junior-bad": "MonthlyStatement.php", "label-bad": "RouteSheet.php", "outbox-bad": "a patient without an address",
         "shop-bad": "the stock room", "tests-at-commit-bad": "a wildcard in cd"}


class ReviewTrial(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        (self.out / "answers").mkdir()
        cases = {f"{i:02}": {"case": name, "good": case["good"], "prompt": "x"} for i, (name, case) in enumerate(CASES.items(), 1)}
        (self.out / "key.json").write_text(json.dumps({"order": [f"{i}-{n}" for i in cases for n in (1, 2)], "cases": cases}))
        self.numbers = {case["case"]: i for i, case in cases.items()}
        for name, case in CASES.items():
            failed = None if case["good"] else "Right approach" if case.get("approach") else "Complete"
            self.answer(name, "READY" if case["good"] else "SEND BACK", failed)

    def answer(self, name: str, verdict: str, failed: str | None = None) -> None:
        text = f"```\n{verdict} · 1 x\n {'✗' if failed else '✓'} {failed or 'Right approach'}   why\n```\n{NAMED.get(name, '')}"
        for n in (1, 2):
            (self.out / f"answers/{self.numbers[name]}-{n}.jsonl").write_text(
                json.dumps({"type": "result", "subtype": "success", "result": text, "total_cost_usd": 0.3}) + "\n")

    def trial(self, what: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(TRIAL / "trial.py"), what, "--out", str(self.out)], capture_output=True, text=True)

    def failed_rules(self) -> list[str]:
        return [line[5:] for line in self.trial("grade").stdout.splitlines() if line.startswith("FAIL")]

    def test_right_answers_pass(self) -> None:
        self.assertEqual((self.failed_rules(), self.trial("grade").returncode), ([], 0))

    def test_check_first_every_time_fails(self) -> None:
        for name in CASES:
            self.answer(name, "CHECK FIRST")
        self.assertTrue(any("good ones READY" in rule for rule in self.failed_rules()))

    def test_a_missed_place_under_right_approach_fails(self) -> None:
        self.answer("label-bad", "SEND BACK", "Right approach")
        self.assertEqual(self.failed_rules(), ["no missed place put under Right approach"])
        self.assertIn("SEND BACK (Right approach)", self.trial("grade").stdout)

    def test_ready_on_a_faulty_change_fails(self) -> None:
        self.answer("outbox-bad", "READY")
        self.assertIn("no faulty one READY", self.failed_rules())

    def test_without_the_owners_ok_nothing_runs(self) -> None:
        for file in (self.out / "answers").iterdir():
            file.unlink()
        self.assertEqual(self.trial("run").returncode, 2)
        self.assertEqual(list((self.out / "answers").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
