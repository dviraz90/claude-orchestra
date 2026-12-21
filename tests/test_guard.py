"""Tests for hooks/orchestra_guard.py. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parent.parent / "hooks" / "orchestra_guard.py"


class GuardCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".claude" / "orchestra").mkdir(parents=True)
        (self.root / "vendor" / "pkg").mkdir(parents=True)
        (self.root / ".claude" / "orchestra-owners").write_text(
            "# glob owner task\nsrc/app/**  builder-1  T1\nsrc/lib/util.py builder-2 T2\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def start_run(self) -> None:
        (self.root / ".claude" / "orchestra" / "run.json").write_text("{}")

    def run_guard(self, event: str, role: str | None = None, **extra: object) -> dict:
        data = {"hook_event_name": event, "cwd": str(self.root), "session_id": "s1", **extra}
        if role:
            data["agent_type"] = f"orchestra:{role}"
            data.setdefault("agent_id", f"a-{role}")
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR", "ORCHESTRA_ROLE")}
        out = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(data),
                             capture_output=True, text=True, env=env, check=True)
        return json.loads(out.stdout) if out.stdout.strip() else {}

    def decision(self, role: str | None, tool: str, **ti: object) -> str:
        out = self.run_guard("PreToolUse", role, tool_name=tool, tool_input=ti)
        return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

    def bash(self, role: str | None, cmd: str) -> str:
        return self.decision(role, "Bash", command=cmd)

    def write(self, role: str | None, path: str) -> str:
        return self.decision(role, "Write", file_path=str(self.root / path), content="x")


class WriteScope(GuardCase):
    def test_read_only_roles_write_nothing(self) -> None:
        for role in ("scout", "reviewer", "auditor", "data-finder", "scribe"):
            self.assertEqual(self.write(role, "notes.md"), "deny", role)

    def test_planner(self) -> None:
        self.assertEqual(self.write("planner", ".claude/plans/feature_42.md"), "allow")
        self.assertEqual(self.write("planner", ".claude/plans/other.md"), "deny")
        self.assertEqual(self.write("planner", "src/app/x.py"), "deny")

    def test_test_author(self) -> None:
        self.assertEqual(self.write("test-author", "tests/test_x.py"), "allow")
        self.assertEqual(self.write("test-author", "server/tests/test_x.py"), "allow")
        self.assertEqual(self.write("test-author", "src/app/x.py"), "deny")

    def test_builder_owners(self) -> None:
        self.assertEqual(self.write("builder", "src/app/deep/x.py"), "allow")
        self.assertEqual(self.write("builder", "src/lib/other.py"), "deny")

    def write_as(self, agent_id: str, path: str) -> str:
        out = self.run_guard("PreToolUse", "builder", agent_id=agent_id, tool_name="Write",
                             tool_input={"file_path": str(self.root / path), "content": "x"})
        return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

    def test_builder_writes_only_its_own_label(self) -> None:
        self.assertEqual(self.write_as("b1", "src/app/x.py"), "allow")    # b1 claims builder-1
        self.assertEqual(self.write_as("b2", "src/app/y.py"), "deny")     # builder-1 is taken
        self.assertEqual(self.write_as("b2", "src/lib/util.py"), "allow")  # b2 claims builder-2
        self.assertEqual(self.write_as("b1", "src/lib/util.py"), "deny")  # not b1's label
        self.assertEqual(self.write_as("b1", "src/app/z.py"), "allow")    # its own label still works
        claims = json.loads((self.root / ".claude" / "orchestra" / "claims.json").read_text())
        self.assertEqual(claims, {"builder-1": "b1", "builder-2": "b2"})

    def test_builder_claim_through_bash(self) -> None:
        self.start_run()
        self.assertEqual(self.write_as("b1", "src/app/x.py"), "allow")
        out = self.run_guard("PreToolUse", "builder", agent_id="b2", tool_name="Bash",
                             tool_input={"command": "echo hi > src/app/y.py"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_path_with_two_labels_is_denied(self) -> None:
        (self.root / ".claude" / "orchestra-owners").write_text(
            "src/** builder-1 T1\nsrc/lib/** builder-2 T2\n")
        self.assertEqual(self.write_as("b1", "src/lib/a.py"), "deny")

    def test_tester_debugger_docs(self) -> None:
        self.assertEqual(self.write("tester", "test_files/out.log"), "allow")
        self.assertEqual(self.write("tester", "tests/test_x.py"), "deny")
        self.assertEqual(self.write("debugger", "test_files/repro.py"), "allow")
        self.assertEqual(self.write("docs-keeper", "docs/a/b.md"), "allow")
        self.assertEqual(self.write("docs-keeper", "docs/a/b.txt"), "deny")

    def test_outside_project(self) -> None:
        self.assertEqual(self.decision("builder", "Write", file_path="/etc/x"), "deny")

    def test_claude_md_only_conductor(self) -> None:
        (self.root / ".claude" / "orchestra-owners").write_text("** builder-1\n")
        self.assertEqual(self.write("builder", "CLAUDE.md"), "deny")
        self.assertEqual(self.write("docs-keeper", "docs/CLAUDE.md"), "deny")
        self.start_run()
        self.assertEqual(self.write(None, "CLAUDE.md"), "allow")

    def test_vendor(self) -> None:
        (self.root / ".claude" / "orchestra-owners").write_text("** builder-1\n")
        self.assertEqual(self.write("builder", "vendor/pkg/a.php"), "deny")
        self.start_run()
        self.assertEqual(self.write(None, "vendor/pkg/a.php"), "deny")
        self.assertEqual(self.bash(None, "echo x > vendor/pkg/a.php"), "deny")

    def test_symlinked_vendor_is_not_real(self) -> None:
        (self.root / "real").mkdir()
        (self.root / "lib").mkdir()
        os.symlink(self.root / "real", self.root / "lib" / "vendor")
        self.start_run()
        self.assertEqual(self.write(None, "lib/vendor/a.php"), "allow")

    def test_composer_and_migration_files_ask(self) -> None:
        (self.root / ".claude" / "orchestra-owners").write_text("** builder-1\n")
        self.assertEqual(self.write("builder", "composer.json"), "ask")
        self.assertEqual(self.write("builder", "server/alembic/versions/001_x.py"), "ask")
        self.assertEqual(self.write("builder", "database/migrations/2026_x.php"), "ask")

    def test_bash_writes_follow_scope(self) -> None:
        self.assertEqual(self.bash("builder", "echo x > src/app/a.py"), "allow")
        self.assertEqual(self.bash("builder", "echo x > src/other.py"), "deny")
        self.assertEqual(self.bash("builder", "sed -i 's/a/b/' src/other.py"), "deny")
        self.assertEqual(self.bash("builder", "cat a | tee src/other.py"), "deny")
        self.assertEqual(self.bash("builder", "ls src 2>&1 | head"), "allow")
        self.assertEqual(self.bash("scout", "rg foo src > /dev/null"), "allow")
        self.assertEqual(self.bash("scout", "rg foo src > out.txt"), "deny")
        self.assertEqual(self.bash("reviewer", "rm -rf src"), "deny")


class GitRules(GuardCase):
    def test_push_merge_denied_for_everyone(self) -> None:
        self.start_run()
        for role in (None, "builder", "tester"):
            self.assertEqual(self.bash(role, "git push origin x"), "deny")
            self.assertEqual(self.bash(role, "git -C . merge main"), "deny")
            self.assertEqual(self.bash(role, "git pull"), "deny")

    def test_only_conductor_commits_on_ok(self) -> None:
        self.start_run()
        self.assertEqual(self.bash("builder", "git add -A"), "deny")
        self.assertEqual(self.bash("scribe", "git commit -m x"), "deny")
        self.assertEqual(self.bash(None, "git add a.py && git commit -m x"), "ask")
        self.assertEqual(self.bash("auditor", "git status && git diff --stat"), "allow")

    def test_no_run_no_rules_for_main_session(self) -> None:
        self.assertEqual(self.bash(None, "git push origin x"), "allow")
        self.assertEqual(self.write(None, "anything.py"), "allow")

    def test_non_orchestra_agents_untouched(self) -> None:
        out = self.run_guard("PreToolUse", None, agent_type="Explore", tool_name="Bash",
                             tool_input={"command": "git commit -m x"})
        self.assertEqual(out, {})
        self.start_run()
        out = self.run_guard("PreToolUse", None, agent_type="Explore", tool_name="Bash",
                             tool_input={"command": "git commit -m x"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


class TestRules(GuardCase):
    def test_only_tester_and_conductor(self) -> None:
        self.start_run()
        self.assertEqual(self.bash("builder", "pytest tests/test_x.py"), "deny")
        self.assertEqual(self.bash("test-author", "vendor/bin/phpunit --filter X"), "deny")
        self.assertEqual(self.bash("debugger", "make test"), "deny")
        self.assertEqual(self.bash("tester", "cd server && python -m pytest -q"), "allow")

    def test_one_at_a_time(self) -> None:
        self.start_run()
        self.assertEqual(self.bash("tester", "pytest -q"), "allow")
        self.assertEqual(self.bash(None, "make test"), "deny")  # tester holds the lock
        self.assertEqual(self.bash("tester", "pytest -q"), "allow")  # same holder may continue
        self.run_guard("PostToolUse", "tester", tool_name="Bash", tool_input={"command": "pytest -q"})
        self.assertEqual(self.bash(None, "make test"), "allow")

    def test_failed_test_run_releases_lock(self) -> None:
        self.start_run()
        self.assertEqual(self.bash("tester", "pytest -q"), "allow")  # a red check: exits non-zero
        self.run_guard("PostToolUseFailure", "tester", tool_name="Bash", tool_input={"command": "pytest -q"})
        self.assertEqual(self.bash(None, "make test"), "allow")

    def test_gates(self) -> None:
        self.start_run()
        self.assertEqual(self.bash(None, "alembic upgrade head"), "ask")
        self.assertEqual(self.bash(None, "php artisan migrate"), "ask")
        self.assertEqual(self.bash("builder", "php artisan migrate"), "deny")
        self.assertEqual(self.bash(None, "composer require foo/bar"), "ask")
        self.assertEqual(self.bash(None, "php artisan migrate:fresh --seed"), "ask")
        self.assertEqual(self.bash(None, "composer show"), "allow")


class DataFinder(GuardCase):
    def test_select_only(self) -> None:
        self.assertEqual(self.bash("data-finder", 'psql -c "SELECT id FROM goals LIMIT 5"'), "allow")
        self.assertEqual(self.bash("data-finder", 'psql -c "DELETE FROM goals"'), "deny")
        self.assertEqual(self.bash("data-finder", "mysql -e 'update users set x=1'"), "deny")
        self.assertEqual(self.bash("data-finder", "psql -f q.sql"), "deny")


class Config(GuardCase):
    def test_config_overrides(self) -> None:
        (self.root / ".claude" / "orchestra.json").write_text(json.dumps({
            "scopes": {"test-author": ["spec/**"]},
            "extra_test_patterns": [r"^\./run-at\b"],
        }))
        self.start_run()
        self.assertEqual(self.write("test-author", "spec/a_spec.rb"), "allow")
        self.assertEqual(self.write("test-author", "tests/test_a.py"), "deny")
        self.assertEqual(self.bash("builder", "./run-at all"), "deny")


class DecidingCheck(GuardCase):
    def stop(self, msg: str, active: bool = False) -> dict:
        return self.run_guard("SubagentStop", "builder", last_assistant_message=msg,
                              stop_hook_active=active)

    def test_report_needs_deciding_check(self) -> None:
        self.assertEqual(self.stop("Result: done\nDeciding check: pytest -q tests/x.py → 1 passed"), {})
        self.assertEqual(self.stop("Result: done\n**Deciding check:** git diff --stat → 2 files"), {})
        self.assertEqual(self.stop("Result: done")["decision"], "block")
        self.assertEqual(self.stop("Result: done", active=True), {})


if __name__ == "__main__":
    unittest.main()
