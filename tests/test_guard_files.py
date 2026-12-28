"""Tests for the guard files, guards/*.json. Run: python3 -m unittest discover -s tests

Each test that changes a guard file works on a copy of the plugin.
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class GuardFiles(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.plugin, self.root = Path(tmp.name).resolve() / "plugin", Path(tmp.name).resolve() / "project"
        for folder in ("agents", "guards", "hooks"):
            shutil.copytree(ROOT / folder, self.plugin / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / ".claude" / "orchestra").mkdir(parents=True)
        self.agents = self.plugin / "guards" / "presets" / "agents.json"

    def start_run(self) -> None:
        (self.root / ".claude" / "orchestra" / "run.json").write_text("{}")

    def guard_agent(self, name: str, guards: dict) -> None:
        self.agents.write_text(json.dumps({**json.loads(self.agents.read_text()), name: guards}))

    def add_guard(self, name: str, **guard: object) -> None:
        (self.plugin / "guards" / f"{name}.json").write_text(json.dumps(guard))

    def hook(self, agent: str | None, event: str = "PreToolUse", **data: object) -> dict:
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR", "ORCHESTRA_ROLE")}
        out = subprocess.run(
            [sys.executable, str(self.plugin / "hooks" / "orchestra_guard.py")], capture_output=True, text=True, env=env,
            input=json.dumps({"hook_event_name": event, "cwd": str(self.root), "session_id": "s",
                              **({"agent_type": agent, "agent_id": f"a-{agent}"} if agent else {}), **data}))
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout) if out.stdout.strip() else {}

    def bash(self, agent: str | None, command: str) -> str:
        out = self.hook(agent, tool_name="Bash", tool_input={"command": command})
        return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

    def write(self, agent: str | None, path: str) -> str:
        out = self.hook(agent, tool_name="Write", tool_input={"file_path": str(self.root / path)})
        return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

    def test_a_new_guard_needs_only_a_file(self) -> None:
        self.assertEqual(self.bash("orchestra:scout", "pytest"), "deny")
        self.add_guard("test-reader", grants=["tests"], checks=["select-only"])
        self.guard_agent("scout", {"test-reader": {}})
        self.assertEqual(self.bash("orchestra:scout", "pytest"), "allow")
        self.assertEqual(self.bash("orchestra:scout", "psql -c 'delete from a'"), "deny")
        self.assertEqual(self.bash("orchestra:scout", "php artisan migrate"), "deny")  # not granted
        self.assertEqual(self.write("orchestra:scout", "a.txt"), "deny")               # nor is writing
        self.assertEqual(self.bash("orchestra:scout", "rm a.txt"), "deny")

    def test_guards_add_up(self) -> None:
        self.guard_agent("debugger", {"scoped-writer": {"paths": ["test_files/**"]}, "select-only": {}, "test-runner": {}})
        self.assertEqual(self.write("orchestra:debugger", "test_files/a.py"), "allow")
        self.assertEqual(self.write("orchestra:debugger", "src/a.py"), "deny")
        self.assertEqual(self.bash("orchestra:debugger", "psql -c 'delete from a'"), "deny")
        self.assertEqual(self.bash("orchestra:debugger", "psql -c 'select 1' > test_files/a"), "allow")
        self.assertEqual(self.bash("orchestra:debugger", "pytest"), "allow")

    def test_the_strictest_guard_wins(self) -> None:
        self.guard_agent("debugger", {"scoped-writer": {"paths": ["test_files/**"]}, "read-only": {}})
        self.assertEqual(self.write("orchestra:debugger", "test_files/a.py"), "deny")
        self.assertEqual(self.bash("orchestra:debugger", "touch test_files/a.py"), "deny")

    def test_an_agent_without_guards_may_do_nothing_special(self) -> None:
        self.guard_agent("builder", {})
        for command in ("pytest", "rm src/a.py", "git add .", "npm install x", "php artisan migrate", "echo x > .env"):
            self.assertEqual(self.bash("orchestra:builder", command), "deny", command)
        self.assertEqual(self.write("orchestra:builder", "src/a.py"), "deny")
        self.assertEqual(self.bash("orchestra:builder", "ls src"), "allow")
        out = self.hook("orchestra:builder", "SubagentStop", last_assistant_message="All done.")
        self.assertEqual(out.get("decision"), "block")  # core always applies: no deciding check

    def test_a_tester_still_asks_for_a_migration(self) -> None:
        self.assertEqual(self.bash("orchestra:tester", "php artisan migrate"), "ask")

    def test_broken_guard_files_deny_specialists_and_nobody_else(self) -> None:
        guards = self.plugin / "guards"
        original = {p: p.read_text() for p in (*guards.glob("*.json"), self.agents)}
        breaks = {
            "not json": lambda: (guards / "core.json").write_text("{"),
            "no core": (guards / "core.json").unlink,
            "no agents": self.agents.unlink,
            "unknown guard": lambda: self.guard_agent("scout", {"read-onyl": {}}),
            "unknown grant": lambda: self.add_guard("read-only", grants=["wirte"]),
            "unknown check": lambda: self.add_guard("read-only", checks=["select"]),
            "unknown key": lambda: self.add_guard("read-only", grant=["write"]),
            "unknown setting": lambda: self.guard_agent("scout", {"read-only": {"paths": ["src/**"]}}),
            "wrong type": lambda: self.guard_agent("planner", {"scoped-writer": {"paths": "src/**"}}),
        }
        for name, damage in breaks.items():
            for path, text in original.items():
                path.write_text(text)
            damage()
            with self.subTest(name):
                for agent in ("orchestra:builder", "scout"):
                    self.assertEqual(self.bash(agent, "ls"), "deny", agent)
                blocked = self.hook("orchestra:builder", tool_name="SubagentHandback", tool_input={"message": "blocked"})
                self.assertEqual(blocked, {})  # it can still report
                for agent in (None, "Explore", "other:builder"):
                    self.assertEqual(self.bash(agent, "ls"), "allow", agent)
        self.start_run()  # the conductor's own rules don't come from the files
        self.assertEqual(self.bash(None, "git push"), "deny")
        self.assertEqual(self.bash(None, "git commit -m x"), "ask")

    def test_the_engine_names_no_agent(self) -> None:
        tree = ast.parse((ROOT / "hooks" / "orchestra_guard.py").read_text())
        texts = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        agents = {p.stem for p in (ROOT / "agents").glob("*.md")} - {"conductor"}
        self.assertEqual(len(agents), 12)
        self.assertEqual(texts & agents, set())


if __name__ == "__main__":
    unittest.main()
