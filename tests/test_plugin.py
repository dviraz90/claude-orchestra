"""Consistency checks for the plugin files. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = sorted((ROOT / "agents").glob("*.md"))
GENERIC = {"specialist-reader", "specialist-writer"}  # for agents the conductor designs: no guards of their own
SHARED_HEADING = "## Rules for every orchestra specialist"

import importlib.util

_spec = importlib.util.spec_from_file_location("orchestra_guard", ROOT / "hooks" / "orchestra_guard.py")
guard = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(guard)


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

    def test_hooks_point_at_the_guard(self) -> None:
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]
        for event in ("PreToolUse", "PostToolUse", "PostToolUseFailure", "SubagentStart", "SubagentStop"):
            self.assertIn(event, hooks, f"{event} must run the guard")
            for entry in hooks[event]:
                for h in entry["hooks"]:
                    self.assertIn("${CLAUDE_PLUGIN_ROOT}/hooks/orchestra_guard.py", h["command"])
        self.assertIn("Agent", hooks["PreToolUse"][0]["matcher"].split("|"))


class Reviewer(unittest.TestCase):
    def test_it_can_only_read(self) -> None:
        self.assertEqual(frontmatter(ROOT / "agents" / "reviewer.md")["tools"], "Read, Grep, Glob")

    def test_it_makes_its_own_list_before_it_sees_the_solution(self) -> None:
        text = (ROOT / "agents" / "reviewer.md").read_text()
        self.assertIn("nothing about your solution", frontmatter(ROOT / "agents" / "reviewer.md")["description"])
        self.assertLess(text.index("Before you open the plan or the diff"), text.index("Only after that, read the plan"))
        self.assertIn("`covered (file:line or test) | not covered | not checked`. `not covered` is a blocker.", text)

    def test_the_reviewer_checks_requirements_then_the_idea_then_the_code(self) -> None:
        text = (ROOT / "agents" / "reviewer.md").read_text().split("**How you work**")[1].split("## Rules")[0]
        self.assertEqual(re.findall(r"(?m)^ *(\d)\. \*\*([^*]+)\*\*", text),
                         [("1", "Requirements."), ("2", "The idea of the solution."), ("3", "The code.")])
        self.assertIn("approved plan, or a fix the user picked", " ".join(text.split()))


class Agents(unittest.TestCase):
    def test_roster_matches_guard(self) -> None:
        names = {frontmatter(p).get("name") for p in AGENTS}
        self.assertEqual(names, guard.ROLES | GENERIC)
        self.assertEqual(guard.ROLES & GENERIC, set())

    def test_generic_agents(self) -> None:
        denied = {name: {t.strip() for t in frontmatter(ROOT / "agents" / f"{name}.md")["disallowedTools"].split(",")}
                  for name in GENERIC}
        self.assertTrue({"Agent", "Write", "Edit", "MultiEdit", "NotebookEdit"} <= denied["specialist-reader"])
        self.assertEqual(denied["specialist-writer"], {"Agent"})

    def test_name_matches_file_and_model_set(self) -> None:
        for p in AGENTS:
            fm = frontmatter(p)
            self.assertEqual(fm.get("name"), p.stem, p.name)
            self.assertIn(fm.get("model"), {"opus", "sonnet", "haiku"}, p.name)

    def test_read_only_roles_cannot_edit(self) -> None:
        for role in guard.READ_ONLY:
            denied = {t.strip() for t in frontmatter(ROOT / "agents" / f"{role}.md")
                      .get("disallowedTools", "").split(",")}
            self.assertTrue({"Write", "Edit"} <= denied, f"{role} must disallow Write and Edit")

    def test_shared_rules_identical(self) -> None:
        blocks = {}
        for p in AGENTS:
            text = p.read_text()
            self.assertIn(SHARED_HEADING, text, p.name)
            blocks[p.name] = text[text.index(SHARED_HEADING):]
        reference = blocks[AGENTS[0].name]
        for name, block in blocks.items():
            self.assertEqual(block, reference, f"{name}: shared rules and report block drifted")


if __name__ == "__main__":
    unittest.main()
