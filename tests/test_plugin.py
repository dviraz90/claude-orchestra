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

    def test_the_reviewer_checks_requirements_then_the_idea_then_the_code(self) -> None:
        text = (ROOT / "agents" / "reviewer.md").read_text().split("**How you work**")[1]
        self.assertEqual(re.findall(r"(?m)^ *(\d)\. \*\*([^*]+)\*\*", text),
                         [("1", "Requirements."), ("2", "The idea of the solution."), ("3", "The code.")])
        self.assertIn("approved plan, or a fix the user picked", " ".join(text.split()))


class TicketPr(unittest.TestCase):
    def test_only_the_user_starts_it(self) -> None:
        self.assertEqual([p.name for p in (ROOT / "skills").iterdir()], ["ticket-pr"])
        head = frontmatter(ROOT / "skills" / "ticket-pr" / "SKILL.md")
        self.assertEqual((head["name"], head["disable-model-invocation"]), ("ticket-pr", "true"))


if __name__ == "__main__":
    unittest.main()
