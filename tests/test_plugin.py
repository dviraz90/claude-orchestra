"""Consistency checks for the plugin files. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    out: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


class Manifests(unittest.TestCase):
    def test_versions_match(self) -> None:
        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
        market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
        entry = next(p for p in market["plugins"] if p["name"] == plugin["name"])
        if entry["source"] == "./":
            self.assertEqual(entry["version"], plugin["version"],
                             "bump the version in plugin.json and marketplace.json together")
        else:  # main holds the next major version, and the marketplace offers a release
            self.assertEqual(entry["source"]["ref"], "v" + entry["version"])
            self.assertIn("-", plugin["version"], "a final version: point the marketplace entry at main again")

    def test_hooks_point_at_the_guard(self) -> None:
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]
        self.assertEqual(set(hooks), {"SessionStart", "PreToolUse"})
        (entry,) = hooks["PreToolUse"]
        self.assertEqual(entry["matcher"].split("|"), ["Bash", "Edit", "Write", "MultiEdit", "NotebookEdit"])
        self.assertEqual([h["command"] for h in entry["hooks"]], ['python3 "${CLAUDE_PLUGIN_ROOT}/hooks/orchestra_guard.py"'])


class Reviewer(unittest.TestCase):
    CHECKS = ["Right approach", "Complete", "Nothing extra", "Proven", "Fits", "Clear"]

    def test_it_is_the_only_agent(self) -> None:
        self.assertEqual([p.name for p in (ROOT / "agents").iterdir()], ["reviewer.md"])
        self.assertEqual(frontmatter(ROOT / "agents" / "reviewer.md")["name"], "reviewer")

    def test_it_can_only_read(self) -> None:
        self.assertEqual(frontmatter(ROOT / "agents" / "reviewer.md")["tools"], "Read, Grep, Glob")

    def test_it_makes_its_own_list_before_it_sees_the_solution(self) -> None:
        text = (ROOT / "agents" / "reviewer.md").read_text()
        self.assertIn("nothing about your solution", frontmatter(ROOT / "agents" / "reviewer.md")["description"])
        self.assertLess(text.index("Before you open the plan or the diff"), text.index("Only after that, read the plan"))
        self.assertIn("`covered (file:line or test) | not covered | not checked`. `not covered` is a blocker.", text)

    def test_the_reviewer_checks_the_approach_first_and_then_the_rest(self) -> None:
        text = (ROOT / "agents" / "reviewer.md").read_text().split("**How you work**")[1]
        self.assertEqual(re.findall(r"(?m)^ *(\d)\. \*\*([^*]+)\*\*", text),
                         [(str(i + 1), check + ".") for i, check in enumerate(self.CHECKS)])
        self.assertIn("approved plan, or a fix the user picked", " ".join(text.split()))

    def part(self, title: str) -> str:
        return (ROOT / "agents" / "reviewer.md").read_text().split(f"**{title}**")[1].split("\n**")[0]

    def test_the_first_verdict_that_fits_counts(self) -> None:
        text = self.part("The verdict")
        self.assertEqual(re.findall(r"(?m)^\d\. (.+?)(?:,| →|:)", text),
                         ["SEND BACK", "TOO BIG TO JUDGE", "SEND BACK", "CHECK FIRST", "READY"])
        self.assertIn("In doubt: CHECK FIRST, never READY", text)

    def test_the_screen_has_all_checks_and_only_the_user_answers_the_last(self) -> None:
        screen = self.part("The screen").split("```")[1]
        checks = re.findall(r"(?m)^ (.) (\w+(?: \w+)?)  ", screen)
        self.assertEqual([check for _, check in checks], self.CHECKS)
        self.assertEqual([check for mark, check in checks if mark == "?"], ["Clear"])
        self.assertIn("never a pass", " ".join(self.part("How you work").split()))

    def test_a_forgotten_place_is_not_a_wrong_approach(self) -> None:
        text = " ".join(self.part("How you work").split())
        approach, complete = text[text.index("**Right approach.**"):text.index("**Nothing extra.**")].split("**Complete.**")
        self.assertIn("only if the idea itself can't work, isn't safe or goes against the ticket", approach)
        self.assertIn("A place or case that the idea could cover but the code misses belongs to Complete", approach)
        self.assertNotIn("every place", approach)
        self.assertIn("`not covered` is a blocker", complete)

    def test_the_result_of_the_tests_comes_from_the_record(self) -> None:
        script = (ROOT / "hooks" / "full_tests.py").read_text()
        text = self.part("How you work")
        self.assertIn(".claude/orchestra/tests.json", text)
        for key in ("exit_code", "counts"):
            self.assertIn(f"`{key}`", text)
            self.assertIn(f'"{key}":', script)

    def test_at_most_two_rounds_of_fixes(self) -> None:
        self.assertIn("at most two rounds", frontmatter(ROOT / "agents" / "reviewer.md")["description"])


class TicketPr(unittest.TestCase):
    def test_only_the_user_starts_it(self) -> None:
        self.assertEqual([p.name for p in (ROOT / "skills").iterdir()], ["ticket-pr"])
        head = frontmatter(ROOT / "skills" / "ticket-pr" / "SKILL.md")
        self.assertEqual((head["name"], head["disable-model-invocation"]), ("ticket-pr", "true"))


if __name__ == "__main__":
    unittest.main()
