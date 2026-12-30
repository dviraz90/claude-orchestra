"""Consistency checks for the plugin files. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONDUCTOR = ROOT / "agents" / "conductor.md"  # the main-session agent, not a specialist
AGENTS = sorted(p for p in (ROOT / "agents").glob("*.md") if p != CONDUCTOR)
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


class LeanSkill(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = (ROOT / "skills" / "lean" / "SKILL.md").read_text()
        self.review = (ROOT / "skills" / "lean" / "review.md").read_text()

    def test_it_stays_short(self) -> None:
        self.assertLessEqual(len(self.skill.split()), 1200)

    def test_the_files_and_agents_it_names_exist(self) -> None:
        paths = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w/.-]+\w)", self.skill)
        self.assertEqual(set(paths), {"hooks/full_tests.py", "skills/lean/review.md"})
        for path in paths:
            self.assertTrue((ROOT / path).is_file(), path)
        agents = set(re.findall(r"orchestra:([\w-]+)", self.skill)) - {"lean"}
        self.assertEqual(agents, {"reviewer", "scout", "debugger"})
        self.assertLessEqual(agents, guard.ROLES)

    def test_its_run_shows_the_test_result_at_the_commit(self) -> None:
        self.assertIn('{"workflow":"lean"', self.skill)  # what the guard looks for
        self.assertIn(guard.full_tests.KEY, self.skill)

    def test_only_risky_changes_have_their_plan_reviewed(self) -> None:
        full = " ".join(self.skill.split("- **Risky**")[1].split("- **Short**")[0].split())
        self.assertIn("the reviewer also checks the plan", full)
        self.assertIn("Risky: have it reviewed", self.skill.split("## 2. Plan")[1].split("\n## 3.")[0])
        for risk in ("data or schema", "permissions", "money", "personal data", "public interface of a shared package"):
            self.assertIn(risk, full)

    def test_the_user_approves_the_plan_before_the_work(self) -> None:
        self.assertIn("**stop until the user approves the plan**", " ".join(self.skill.split("## 3. Build")[0].split()))

    def test_every_path_checks_its_own_diff(self) -> None:
        self.assertIn("check your diff against the ticket", self.skill.split("## 3. Build")[1].split("\n## ")[0])
        self.assertIn("check it as in step 3", self.skill.split("- **Short**")[1].split("- **Normal**")[0])

    def test_the_commit_screen(self) -> None:
        screen = self.skill.split("## 6. Commit screen")[1].split("```")[1]
        self.assertEqual(re.findall(r"(?m)^([A-Z][\w ]+):", screen), ["Tests", "Read yourself", "Checked", "Not checked", "Impact"])

    def test_the_reviewer_makes_its_own_list_first(self) -> None:
        steps = re.findall(r"(?m)^## \d\. (.+)$", self.review)
        self.assertEqual(steps, ["The requirements", "The idea of the solution", "The code"])
        self.assertLess(self.review.index("Before you open the plan or the diff"), self.review.index("*Findings*"))
        self.assertIn("covered (file:line or test) | not covered | not checked", self.review)
        brief, after = self.skill.split("## 5. Review")[1].split("## 6.")[0].split("A requirement without a line")
        self.assertIn("nothing about your solution", brief)
        self.assertIn("`not covered` or a blocker: fix it", after)
        self.assertIn("`not covered` is a blocker", self.review)
        self.assertLess(brief.index("text of the ticket"), brief.index("review.md"))
        self.assertLess(brief.index("review.md"), brief.index("path of the plan"))


class ConductorSkill(unittest.TestCase):
    def test_workflows_point_at_existing_sections(self) -> None:
        skill = (ROOT / "skills" / "conductor" / "SKILL.md").read_text()
        workflows = (ROOT / "skills" / "conductor" / "references" / "workflows.md").read_text()
        for ref in re.findall(r"\(\*([^*]+)\*\)", workflows):
            self.assertIn(f"## {ref}", skill, f"workflows.md refers to a missing SKILL.md section: {ref}")


    def test_whole_ticket_uses_known_workflows(self) -> None:
        skill = (ROOT / "skills" / "conductor" / "SKILL.md").read_text()
        workflows = (ROOT / "skills" / "conductor" / "references" / "workflows.md").read_text()
        section = skill.split("## The whole ticket")[1].split("\n## ")[0]
        steps = {m for row in section.splitlines() if row.startswith("|")
                 for m in re.findall(r"\| `(\w+)`[^|]*\|$", row)}
        self.assertEqual(steps, {"plan", "deliver", "bugfix", "ready", "feedback"})
        for step in steps | {"close"}:
            self.assertRegex(workflows, rf"(?m)^## {step}\b")

    def test_every_plan_gets_exactly_one_mode(self) -> None:
        skill = (ROOT / "skills" / "conductor" / "SKILL.md").read_text()
        workflows = (ROOT / "skills" / "conductor" / "references" / "workflows.md").read_text()
        step = skill.split("3. Pick the mode")[1].split("\n4. ")[0]
        self.assertIn("first row that fits", step)
        rows = re.findall(r"(?m)^ *\| (.+?) \| \*\*(\w+)\*\* \|", step)
        modes = [mode.lower() for _, mode in rows]
        self.assertEqual(modes, ["lite", "team", "sequence"])
        self.assertEqual(rows[-1][0], "Anything else")
        for mode in modes:
            self.assertRegex(workflows, rf"(?m)^## deliver \({mode} mode\)$")
            self.assertIn(f"--{mode}", skill.split("\n---\n")[0])


    def test_every_agent_has_needs_and_promises(self) -> None:
        skill = (ROOT / "skills" / "conductor" / "SKILL.md").read_text()
        section = skill.split("## Before an agent starts")[1].split("\n## ")[0]
        rows = re.findall(r"(?m)^\| ([^|]+) \| ([^|]+) \| ([^|]+) \|$", section)[1:]
        self.assertEqual({name for names, _, _ in rows for name in names.split(", ")}, guard.ROLES | {"registered agents"})

    def test_the_plan_sets_each_tasks_check_and_the_brief_passes_it_on(self) -> None:
        references = ROOT / "skills" / "conductor" / "references"
        (header,) = re.findall(r"(?m)^\| ID \|.*$", (references / "workflows.md").read_text())
        self.assertIn("| Check |", header)
        self.assertIn("Check", (ROOT / "agents" / "planner.md").read_text().split("## Rules")[0])
        brief = (references / "briefs.md").read_text().split("```")[1]
        self.assertRegex(brief, r"(?m)^Check: ")
        for p in AGENTS:
            self.assertIn("`Check:`", p.read_text(), p.name)

    def test_the_reviewer_checks_requirements_then_the_idea_then_the_code(self) -> None:
        text = (ROOT / "agents" / "reviewer.md").read_text().split("**How you work**")[1].split("## Rules")[0]
        self.assertEqual(re.findall(r"(?m)^ *(\d)\. \*\*([^*]+)\*\*", text),
                         [("1", "Requirements."), ("2", "The idea of the solution."), ("3", "The code.")])
        self.assertIn("approved plan, or a fix the user picked", " ".join(text.split()))

    def test_the_model_and_effort_table_matches_the_guard_and_the_agents(self) -> None:
        skill = (ROOT / "skills" / "conductor" / "SKILL.md").read_text()
        section = skill.split("### Model and effort")[1].split("\n### ")[0]
        rows = re.findall(r"(?m)^\| (\d) \| [^|]+ \| (\w+) \| (\w+) \|$", section)
        self.assertEqual([(model, effort) for _, model, effort in rows], guard.SETUPS)
        self.assertEqual([n for n, _, _ in rows], ["1", "2", "3", "4"])
        roster = dict(re.findall(r"(?m)^\| ([\w-]+) \| .* \| (\d)[^|]*\|$", skill.split("## Roster")[1].split("\n### ")[0]))
        for p in AGENTS:
            fm = frontmatter(p)
            setup = (fm.get("model"), fm.get("effort"))
            self.assertIn(setup, guard.SETUPS, p.name)
            if p.stem not in GENERIC:
                self.assertEqual(guard.SETUPS[int(roster[p.stem]) - 1], setup, p.name)
        self.assertIn("--setups", section)
        for verdict in ("use …", "instructions need work", "not in the table"):
            self.assertIn(f"`{verdict}`", section)

    def test_only_plan_review_has_its_own_limit(self) -> None:
        workflows = (ROOT / "skills" / "conductor" / "references" / "workflows.md").read_text()
        limits = [line for line in workflows.splitlines() if re.search(r"(?i)\bmax\b|\d+ rounds", line)]
        self.assertEqual(len(limits), 1, limits)
        self.assertIn(limits[0], workflows.split("## plan\n")[1].split("\n## ")[0])

    def test_the_form_gives_guards_that_can_be_registered(self) -> None:
        skill = (ROOT / "skills" / "conductor" / "SKILL.md").read_text()
        section = skill.split("### Designing a new agent")[1].split("\n## ")[0]
        rows = re.findall(r"(?m)^ *\| ([^|]+\?|None of these) \| [^|`]*`([\w-]+)`", section)
        self.assertEqual([name for _, name in rows], ["scoped-writer", "test-runner", "select-only", "read-only"])
        for _, name in rows:
            self.assertIn(name, guard.GUARDS)
        for name in GENERIC:
            self.assertIn(f"orchestra:{name}", section)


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

    def test_conductor_agent(self) -> None:
        fm = frontmatter(CONDUCTOR)
        self.assertEqual(fm.get("name"), "conductor")
        self.assertIn(fm.get("model"), {"opus", "sonnet", "haiku"})
        self.assertNotIn("disallowedTools", fm, "the conductor needs Agent, Bash and git")
        self.assertNotIn("conductor", guard.ROLES, "the conductor is not a specialist role")
        body = CONDUCTOR.read_text()
        self.assertIn("orchestra:conductor", body, "it must load the conductor skill")
        self.assertIn("*Any request*", body)
        self.assertIn("## Any request", (ROOT / "skills" / "conductor" / "SKILL.md").read_text())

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
