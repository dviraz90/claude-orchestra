"""Tests for hooks/session_start.py. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "hooks" / "session_start.py"


class SessionStart(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "project"
        (self.root / ".claude").mkdir(parents=True)
        (self.root / "src").mkdir()

    def start(self, folder: str = ".", **env: str) -> str:
        clean = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        out = subprocess.run([sys.executable, str(SCRIPT)], cwd=self.root / folder, env={**clean, **env}, capture_output=True,
                             text=True, input='{"hook_event_name": "SessionStart", "source": "startup"}')
        self.assertEqual((out.returncode, out.stderr), (0, ""))
        return out.stdout

    def test_a_project_without_the_file_gets_nothing(self) -> None:
        self.assertEqual(self.start(), "")

    def test_a_project_with_the_file_gets_the_rules(self) -> None:
        for text in ('{"full_test_command": "true"}', "{}", "{ broken"):
            (self.root / ".claude/orchestra.json").write_text(text)
            for folder in (".", "src"):
                self.assertIn("wait for the user's approval", self.start(folder))
        self.assertIn("wait for the user's approval", self.start("..", CLAUDE_PROJECT_DIR=str(self.root)))

    def test_what_the_rules_name_exists(self) -> None:
        (self.root / ".claude/orchestra.json").write_text("{}")
        rules = self.start()
        (script,) = re.findall(r'python3 "([^"]+)"', rules)
        self.assertEqual(Path(script), ROOT / "hooks" / "full_tests.py")
        self.assertTrue(Path(script).is_file())
        self.assertEqual(re.findall(r"orchestra:([\w-]+)", rules), ["reviewer"])
        self.assertIn(".claude/orchestra/review.diff", rules)
        self.assertIn('".claude/orchestra/review.diff"', (ROOT / "hooks" / "full_tests.py").read_text())

    def test_it_names_the_keys_that_no_longer_work(self) -> None:
        (self.root / ".claude/orchestra.json").write_text('{"full_test_command": "true", "extra_approval_paths": [], "tdd": true}')
        self.assertIn("do nothing since orchestra 3.0: extra_approval_paths, tdd.", self.start())
        for text in ('{"full_test_command": "true"}', "{}", "5", "{ broken"):
            (self.root / ".claude/orchestra.json").write_text(text)
            self.assertNotIn("do nothing", self.start())

    def test_a_ticket_starts_with_a_fetch(self) -> None:
        (self.root / ".claude/orchestra.json").write_text("{}")
        rules = self.start()
        self.assertLess(rules.index("git fetch origin"), rules.index("write a short plan"))
        self.assertIn("Don't merge or rebase without asking", rules)

    def test_the_rules_stay_short(self) -> None:
        (self.root / ".claude/orchestra.json").write_text("{}")
        self.assertLessEqual(len(self.start().split()), 170)

    def test_the_hook_runs_at_every_start_also_after_a_compaction(self) -> None:
        (entry,) = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]["SessionStart"]
        self.assertNotIn("matcher", entry)
        self.assertEqual([h["command"] for h in entry["hooks"]], ['python3 "${CLAUDE_PLUGIN_ROOT}/hooks/session_start.py"'])


if __name__ == "__main__":
    unittest.main()
