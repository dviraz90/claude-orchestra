"""Tests for hooks/orchestra_guard.py. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parent.parent / "hooks" / "orchestra_guard.py"


class GuardCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()  # /var -> /private/var on macOS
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

    def stop_builder(self, agent_id: str, msg: str = "Deciding check: ls → ok") -> None:
        self.run_guard("SubagentStop", "builder", agent_id=agent_id, last_assistant_message=msg)

    def test_replacement_takes_over_a_stopped_builders_label(self) -> None:
        self.assertEqual(self.write_as("b1", "src/app/x.py"), "allow")
        self.assertEqual(self.write_as("b3", "src/app/x.py"), "deny")     # b1 is still working
        self.stop_builder("b1", "cut off, no report")
        self.assertEqual(self.write_as("b3", "src/app/x.py"), "allow")    # b3 replaces b1
        self.assertEqual(self.write_as("b1", "src/app/x.py"), "deny")     # one builder per label

    def test_stopped_builder_keeps_its_label_until_replaced(self) -> None:
        self.assertEqual(self.write_as("b1", "src/app/x.py"), "allow")
        self.assertEqual(self.write_as("b2", "src/lib/util.py"), "allow")
        self.stop_builder("b1")
        self.assertEqual(self.write_as("b2", "src/app/x.py"), "deny")     # b2 has a label already
        self.assertEqual(self.write_as("b1", "src/lib/util.py"), "deny")
        self.assertEqual(self.write_as("b1", "src/app/x.py"), "allow")    # back to fix review findings
        self.assertEqual(self.write_as("b3", "src/app/x.py"), "deny")     # so no longer up for takeover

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

    def test_composer_and_migration_files_ask_the_conductor(self) -> None:
        self.start_run()
        self.assertEqual(self.write(None, "composer.json"), "ask")
        self.assertEqual(self.write(None, "server/alembic/versions/001_x.py"), "ask")
        self.assertEqual(self.write(None, "database/migrations/2026_x.php"), "ask")

    def test_conductor_shell_writes_ask_like_write_does(self) -> None:
        (self.root / "database" / "migrations").mkdir(parents=True)
        mig = "database/migrations/2026_x.php"
        asks = ["sed -i 's/a/b/' composer.json", "sed -Ei 's/a/b/' composer.json",
                "sed --in-place=.bak 's/a/b/' composer.json", "sed -i --expression=s/a/b/ composer.json",
                "perl -pi -e 's/a/b/' composer.json", "echo '{}' > composer.json",
                "echo '{}' | tee composer.lock", "cd server && sed -i 's/a/b/' composer.json",
                "f=composer.json; echo x > $f", heredoc(mig, "<?php"), f"rm {mig}",
                f"mv {mig} old.php", "rm -rf database/migrations", "cp /tmp/composer.json .",
                "cp /tmp/2026_x.php database/migrations", "cp /tmp/2026_x.php database/migrations/"]
        for cmd in asks:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash(None, cmd), "allow")  # no run, no rules
        self.start_run()
        for cmd in asks:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash(None, cmd), "ask")
        for cmd in ("cat composer.json", "sed -n 1,5p composer.json", "sed 's/a/b/' composer.json",
                    "cp composer.json /tmp/backup.json", "mkdir -p database/migrations",
                    "sed -i 's/a/b/' src/app/x.py", "echo x > tests/migrations/test_x.py"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash(None, cmd), "allow")
        # an approval is not mixed with other writes
        for cmd in ("sed -i 's/a/b/' composer.json && echo x > .claude/x",
                    "echo x | tee composer.json .claude/x"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash(None, cmd), "deny")

    def test_clustered_in_place_flags_are_writes(self) -> None:
        for cmd in ("sed -Ei 's/a/b/' src/other.py", "perl -pi -e 's/a/b/' src/other.py"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash("builder", cmd), "deny")
                self.assertEqual(self.bash("scout", cmd), "deny")
        self.assertEqual(self.bash("builder", "perl -pi -e 's/a/b/' src/app/a.py"), "allow")
        self.assertEqual(self.bash("scout", "perl -ne 'print if /x/' src/other.py"), "allow")

    SENSITIVE = ["CLAUDE.md", "composer.json", "database/migrations/2026_x.php",
                 ".claude/orchestra-owners", ".claude/orchestra/state.md", ".claude/orchestra.json",
                 ".claude/settings.json", ".claude/settings.local.json", ".git/config"]

    def test_only_the_conductor_writes_sensitive_files(self) -> None:
        (self.root / ".claude" / "orchestra-owners").write_text("** builder-1\n")  # owns every path
        self.start_run()
        for rel in self.SENSITIVE:
            with self.subTest(rel=rel):
                self.assertEqual(self.write("builder", rel), "deny")
                self.assertEqual(self.bash("builder", f"echo x > {rel}"), "deny")
                out = self.run_guard("PreToolUse", None, agent_type="Explore", agent_id="e-1",
                                     tool_name="Write",
                                     tool_input={"file_path": str(self.root / rel), "content": "x"})
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
                out = self.run_guard("PreToolUse", None, agent_type="Explore", agent_id="e-1",
                                     tool_name="Bash", tool_input={"command": f"echo x > {rel}"})
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
                self.assertIn(self.write(None, rel), ("allow", "ask"))
        self.assertEqual(self.write("planner", ".claude/plans/feature_1.md"), "allow")

    def explore(self, tool: str, **ti: object) -> str:
        out = self.run_guard("PreToolUse", None, agent_type="Explore", agent_id="e-1",
                             tool_name=tool, tool_input=ti)
        return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

    def test_sensitive_files_other_write_forms(self) -> None:
        (self.root / ".claude" / "orchestra-owners").write_text("** builder-1\n")
        # specialists are guarded even with no run
        self.assertEqual(self.write("builder", ".claude/settings.json"), "deny")
        self.assertEqual(self.decision("builder", "MultiEdit", file_path=str(self.root / "CLAUDE.md"),
                                       edits=[]), "deny")
        self.assertEqual(self.decision("builder", "NotebookEdit",
                                       notebook_path=str(self.root / ".git" / "x.ipynb")), "deny")
        self.assertEqual(self.bash("builder", "cd .claude && echo x > settings.json"), "deny")
        # other agents: free outside a run, guarded inside one
        self.assertEqual(self.explore("Write", file_path=str(self.root / "CLAUDE.md"), content="x"), "allow")
        self.start_run()
        self.assertEqual(self.explore("Bash", command="cd .claude && echo x > settings.json"), "deny")
        self.assertEqual(self.explore("MultiEdit", file_path=str(self.root / "composer.json"), edits=[]), "deny")

    def test_sensitive_file_through_a_symlink(self) -> None:
        (self.root / ".claude" / "orchestra-owners").write_text("src/app/** builder-1\n")
        (self.root / ".git" / "hooks").mkdir(parents=True)
        (self.root / "src" / "app").mkdir(parents=True)
        (self.root / "src" / "app" / "g").symlink_to(self.root / ".git")
        self.assertEqual(self.write("builder", "src/app/g/hooks/pre-commit"), "deny")
        self.start_run()
        self.assertEqual(self.explore("Write", file_path=str(self.root / "src/app/g/config"), content="x"),
                         "deny")

    @unittest.skipUnless(sys.platform in ("darwin", "win32"), "case-insensitive file systems only")
    def test_sensitive_file_in_other_case(self) -> None:
        (self.root / ".claude" / "orchestra-owners").write_text("** builder-1\n")
        for rel in (".GIT/config", ".Claude/Settings.json", "Composer.JSON", "claude.md"):
            with self.subTest(rel=rel):
                self.assertEqual(self.write("builder", rel), "deny")

    def test_migration_tests_and_docs_are_not_migrations(self) -> None:
        self.assertEqual(self.write("test-author", "tests/migrations/test_0005.py"), "allow")
        (self.root / ".claude" / "orchestra.json").write_text('{"scopes": {"docs-keeper": ["docs/**"]}}')
        self.assertEqual(self.write("docs-keeper", "docs/migrations/upgrade.md"), "allow")
        self.assertEqual(self.write("test-author", "tests/../app/migrations/0005.py"), "deny")

    def test_bash_writes_follow_scope(self) -> None:
        self.assertEqual(self.bash("builder", "echo x > src/app/a.py"), "allow")
        self.assertEqual(self.bash("builder", "echo x > src/other.py"), "deny")
        self.assertEqual(self.bash("builder", "sed -i 's/a/b/' src/other.py"), "deny")
        self.assertEqual(self.bash("builder", "cat a | tee src/other.py"), "deny")
        self.assertEqual(self.bash("builder", "ls src 2>&1 | head"), "allow")
        self.assertEqual(self.bash("scout", "rg foo src > /dev/null"), "allow")
        self.assertEqual(self.bash("scout", "rg foo src > out.txt"), "deny")
        self.assertEqual(self.bash("reviewer", "rm -rf src"), "deny")


def heredoc(path: str, body: str, delim: str = "'EOF'") -> str:
    return f"cat > {path} <<{delim}\n{body}\nEOF"


class ShellParsing(GuardCase):
    """File content written through the shell is data; everything the shell runs is checked."""

    def check(self, role: str | None, want: str, *cmds: str) -> None:
        for cmd in cmds:
            with self.subTest(role=role, cmd=cmd):
                self.assertEqual(self.bash(role, cmd), want)

    def test_file_content_is_not_a_command(self) -> None:
        for body in (
            "<?php\n$x->total(); // 99.9 -> 99\n['a' => 1];", "def f(x: int) -> int:\n    return x > 1",
            "const f = (x: number) => x;", "if total > limit { return }", "> quoted note\n\nIt's fine; don't stop.",
            'say "hi', "rm -rf src\ngit push\npytest -q", "cost `x` $(y)",
        ):
            self.check("test-author", "allow", heredoc("tests/a.txt", body))
            self.check("test-author", "deny", heredoc("src/a.txt", body))
            self.check("reviewer", "deny", heredoc("tests/a.txt", body))

    def test_heredoc_forms(self) -> None:
        self.check("test-author", "allow",
                   heredoc("tests/a", "a -> b", "EOF"), heredoc("tests/a", "a -> b", '"EOF"'),
                   heredoc("tests/a", "a -> b", "\\EOF"), "cat <<-EOF > tests/a\n\ta -> b\n\tEOF",
                   "cat <<'EOF' | tee tests/a\na -> b\nEOF", "tee tests/a <<'EOF'\na -> b\nEOF",
                   "cat > tests/a <<'A'\nx -> y\nA\ncat > tests/b <<'B'\nx -> y\nB",
                   "cat <<'A' <<'B' > tests/a\nx -> y\nA\nx -> y\nB")

    def test_commands_around_a_heredoc_are_checked(self) -> None:
        self.check("test-author", "deny",
                   heredoc("tests/a", "x") + "\nrm -rf src", "rm -rf src && " + heredoc("tests/a", "x"),
                   "cat > tests/a <<'EOF' && rm -rf src\nx\nEOF", heredoc("tests/a", "x") + "\ngit push",
                   "cat > tests/a <<'A'\nx\nA\ncat > src/b <<'B'\nx\nB",
                   "cat <<'EOF' | tee src/a\nx\nEOF")

    def test_heredoc_that_runs_is_checked(self) -> None:
        run = "\nrm -rf src\nEOF"
        self.check("test-author", "deny",
                   "bash <<'EOF'" + run, "sh -s <<EOF" + run, "cat <<'EOF' | bash" + run,
                   "cat <<'EOF' | sudo sh" + run, "cat <<'EOF' | tee tests/a | bash" + run,
                   "(cat <<'EOF') | bash" + run, "xargs -I{} sh -c {} <<'EOF'" + run,
                   "cat <<'EOF' | while read l; do $l; done" + run, "cat > tests/a > >(bash) <<'EOF'" + run,
                   "cat > tests/a.sh <<'EOF'" + run + "\nbash tests/a.sh",
                   "cat > tests/a.sh <<'EOF'" + run + "\nchmod +x tests/a.sh && ./tests/a.sh",
                   "cat > tests/a <<EOF\n$(rm -rf src)\nEOF")

    def test_what_only_looks_like_a_heredoc(self) -> None:
        self.check("test-author", "deny",
                   "echo '<<EOF'\nrm -rf src\nEOF", 'echo "<<EOF"\nrm -rf src\nEOF',
                   "# <<EOF\nrm -rf src\nEOF", "echo \\<<EOF\nrm -rf src\nEOF",
                   "cat <<<EOF\nrm -rf src\nEOF", "echo $((1<<EOF))\nrm -rf src\nEOF",
                   "echo $'\\' <<EOF'\nrm -rf src\nEOF", 'echo "$(echo "<<EOF")"\nrm -rf src\nEOF',
                   "a[1<<EOF]=2\nrm -rf src\nEOF]=2", "cat <<EOF\nx\n EOF\nrm -rf src")

    def test_cd_is_followed(self) -> None:
        (self.root / "tests").mkdir()
        (self.root / "src").mkdir()
        self.check("test-author", "allow",
                   "cd tests && echo x > a.txt", "cd tests; echo x > a.txt", "cd tests\necho x > a.txt",
                   "cd tests || exit 1\necho x > a.txt", "(cd src && ls); echo x > tests/a.txt",
                   "mkdir -p tests/new && cd tests/new && echo x > a\necho x > b",
                   f"cd {self.root}/tests && echo x > a.txt", "cd src && echo x > ../tests/a.txt")
        self.check("test-author", "deny",
                   "cd src && echo x > a.txt", "echo x > a.txt",
                   "(cd tests && ls); echo x > a.txt", "(cd tests);rm -rf src", "cd tests | ls; echo x > a.txt",
                   "cd tests & echo x > a.txt", "cd tests || echo x > a.txt", "cd missing; echo x > a.txt",
                   "false && cd tests; echo x > a.txt", "true || cd tests && echo x > a.txt",
                   "false && cd tests && (ls); echo x > a.txt", "cd tests && cd .. && echo x > a.txt",
                   "cd /tmp && echo x > tests/a.txt")
        self.start_run()
        self.check(None, "deny", "cd vendor && echo x > pkg/a.php", "cd vendor/pkg && rm a.php")

    def test_commands_in_blocks_are_checked(self) -> None:
        self.check("test-author", "deny",
                   "if true; then git push; fi", "if git push; then ls; fi", "if ! git push; then ls; fi",
                   "if false; then ls; elif git push; then ls; else rm -rf src; fi", "{ git push; }",
                   "for i in 1 2; do rm -rf src; done", "while true; do git push; done",
                   "until git push; do ls; done", "f() { git push; }; f", "function f { git push; }; f",
                   "if true\nthen\n  git push\nfi", "for i in 1; do if true; then { git push; }; fi; done",
                   "case x in x) git push;; esac", "if true; then vendor/bin/phpunit; fi")
        self.check("test-author", "allow",
                   "if true; then ls; fi", "for f in tests/*.php; do php -l $f; done",
                   "{ echo a; echo b; } > tests/a", "if ls; then echo x > tests/a; fi",
                   "echo if then do git push", "for i in 1; do cat > tests/a <<'EOF'\na -> b\nEOF\ndone")
        self.check("reviewer", "allow", "for f in src/*; do echo $f; cat $f; done",
                   "while read -r l; do echo $l; done < notes.md")
        self.start_run()
        self.check(None, "ask", "if true; then git commit -m x; fi")

    def test_substituted_commands_are_checked(self) -> None:
        self.check("test-author", "deny",
                   "echo `git push`", 'echo "`git push`"', 'echo "$(git push)"', "echo $(git push)",
                   'echo "a $(echo "b $(git push)")"', 'X="$(rm -rf src)"', "echo `echo \\`git push\\``",
                   'cat > tests/a <<EOF\nIt\'s `git push`\nEOF', 'echo "${x}" "$(rm -rf src)"',
                   'echo "$((1+2))" "$(git push)"', 'bash -c "$(cat <<\'EOF\'\nrm -rf src\nEOF\n)"',
                   'echo "$(cat <<\'EOF\'\nit\'s )\nEOF\ngit push)"', "cd src && echo `rm a.py`",
                   'X="$((rm -rf src\n);cat <<-E | cat\n\tx\n\tE\n)"',
                   "echo $(# don't\n)\ngit push\necho $(# don't\n)",
                   'echo "q $((git push); ls)"', 'echo "$((1+$(git push)))"',
                   "cat <<'EOF' | bash\necho \"$(git push)\"\nEOF", "bash <<'EOF'\necho `git push`\nEOF")
        self.check("test-author", "allow",
                   "echo 'run `git push`'", "echo 'run $(git push)'", 'echo "run \\`git push\\`"',
                   'echo "$((1 + (2 * 3)))" > tests/a', 'echo "$(date) $(ls | head -1)"', 'echo "$(ls "tests")" > tests/a',
                   "cat > tests/a <<'EOF'\n`git push` $(git push)\nEOF",
                   "cat > tests/a <<EOF\nIt's $(date): a -> b\nEOF")
        self.start_run()
        self.check(None, "ask", 'git commit -m "$(cat <<\'EOF\'\nDon\'t `git push` -> now\nEOF\n)"')

    def test_a_substitution_does_not_split_the_command_around_it(self) -> None:
        self.check("builder", "deny", "git -C $(pwd) push", "docker compose exec -u $(id -u) app git push",
                   "docker compose exec -u $(id -u):$(id -g) app composer require a/b",
                   "docker run --rm -v $(pwd):/app php:8.3 vendor/bin/phpunit", "npm --prefix $(pwd) install x",
                   "docker run -v ${PWD}:/app -u $(id -u) php:8.3 vendor/bin/phpunit", "git -C ${DIR:-app} push",
                   "git -C $(dirname $(pwd)) push", "git -C $(pwd) push; echo $'x'", "ls $(git push) src",
                   "docker compose exec app ls $(git push)", "echo $(ls; rm -rf src)", "ls $(cd src && rm a.py)")
        # a substitution that prints nothing leaves the rest as the command
        self.check("builder", "deny", "$(true) git push", "$(true) $(true) rm -rf src", "`true` git push")
        self.check("builder", "allow", "git -C $(pwd) status", "ls $(pwd)/src", "docker run -v $(pwd):/app php:8.3 php -v",
                   "for f in $(ls src); do cat $f; done", "echo ${HOME} $(date)")
        self.start_run()
        self.check(None, "deny", "docker compose exec -u $(id -u) app git push", "git -C $(pwd) push")
        self.check(None, "ask", "docker compose exec -u $(id -u):$(id -g) app composer require a/b",
                   "git -C $(pwd) commit -m x", "npm --prefix $(pwd) install x")

    def test_quoted_scripts_are_checked(self) -> None:
        for sub in ("tests", "src"):
            (self.root / sub).mkdir()
        self.check("test-author", "deny",
                   "bash -c 'git push'", 'sh -c "git push"', "bash -lc 'ls && git push'", "/bin/bash -c 'git push'",
                   "bash -euo pipefail -c 'git push'", "bash -c -e 'git push'", "bash --norc -c 'git push'",
                   "sudo -u root bash -c 'git push'", "env A=1 timeout 5 sh -c 'git push'",
                   "eval 'git push'", "eval git push", "bash <<< 'git push'", "ls | xargs -I{} sh -c 'rm src/{}'",
                   "find . -name x -exec sh -c 'git push' \\;", "if true; then bash -c 'git push'; fi",
                   'bash -c "bash -c \'git push\'"', 'echo "$(bash -c \'git push\')"',
                   "bash -c '# a note\ngit push'", "bash -c 'ls\nrm -rf src'", "c='git push'; bash -c \"$c\"",
                   "bash -c 'echo x > src/a.txt'", "bash -c 'cd src && echo x > a.txt'",
                   "cd src && bash -c 'echo x > a.txt'", "bash -c 'vendor/bin/phpunit'", 'bash -c "it\'s"')
        self.check("test-author", "allow",
                   "echo 'git push'", "echo bash -c 'git push'", "grep -r 'bash -c \"git push\"' src",
                   "bash -c 'ls | wc -l'", "bash -c 'echo x > tests/a.txt'", "bash -c 'cd tests && echo x > a.txt'",
                   "bash -c 'echo \"git push\"'", "bash -n tests/a.sh")
        self.check("reviewer", "deny", "bash -c 'rm -rf src'", "bash -c 'echo x > notes.md'")
        self.start_run()
        self.check(None, "deny", "bash -c 'git push'", "bash -c 'cd vendor && rm pkg/a.php'",
                   "git push; bash -c \"it's\"", "bash -c 'git commit -m x; echo x > .claude/x'")
        self.check(None, "ask", "bash -c 'git commit -m x'", "bash -c \"sed -i 's/a/b/' composer.json\"",
                   "sh -c 'composer require a/b'", "bash -c 'cd database/migrations && rm x.php'")
        self.check(None, "allow", "bash -c 'ls'", "bash -c 'echo x > src/a.txt'")

    def test_continued_lines_are_one_command(self) -> None:
        self.check("test-author", "deny", "git \\\n  push", "bash -c 'git \\\n  push'")
        self.check("test-author", "allow", "echo a \\\n  git push")

    HIDDEN_PUSH = (
        # text piped to a shell, or read by one
        "echo 'git push' | bash", 'echo "git push" | sh -s', "echo -n git push | sudo bash", "printf 'git push\\n' | bash",
        "printf 'git %s' push | bash", "printf '%s\\n' ls 'git push' | bash -", "echo 'ls\ngit push' | bash -s -- a b",
        "echo 'git push' | tee /dev/null | bash", "(echo ls; echo 'git push') | bash", "c='git push'; echo $c | bash",
        "bash <(echo 'git push')", "source <(echo 'git push')", ". <(printf 'git push')", "bash < <(echo 'git push')",
        'bash -c "$(echo git push)"', 'eval "$(echo git push)"', "$(echo git push)", "eval `echo git push`",
        "bash -s x <<< 'git push'", "echo 'git push' | ssh host",
        # xargs, su and ssh
        "ls | xargs git push", "ls | xargs -n1 -I {} git push {}", "ls | xargs -0rn 1 git push", "xargs -a f git push",
        "ls | xargs --max-args 1 git push", "echo push | xargs git", "echo push | xargs -I{} git {}",
        "ls | sudo xargs git push", "ls | xargs env A=1 git push", "ls | xargs bash -c 'git push'",
        "su -c 'git push'", "su root -c 'git push'", "su - root -c 'git push'", "su --command='git push' root", "su -lc 'git push'",
        "ssh host git push", "ssh -p 22 -i key user@host 'cd app && git push'", "ssh -tt host -- git push",
        "ssh -oBatchMode=yes host \"bash -c 'git push'\"",
    )

    def test_commands_handed_to_something_else(self) -> None:
        self.start_run()
        for role in (None, "test-author", "reviewer"):
            self.check(role, "deny", *self.HIDDEN_PUSH)

    def test_handed_commands_follow_every_rule(self) -> None:
        self.start_run()
        self.check("test-author", "deny", "ls | xargs rm", "echo src/a.py | xargs rm", "echo 'rm -rf src' | bash",
                   "ls | xargs vendor/bin/phpunit", "ls | xargs -I{} cp {} src/")
        self.check("reviewer", "deny", "ls | xargs rm", "ssh host 'rm x'", "echo 'echo x > a' | bash")
        self.check(None, "deny", "ls vendor | xargs -I{} rm vendor/{}")
        self.check(None, "ask", "git ls-files -m | xargs git commit -m x", "echo x | xargs composer require",
                   "su -c 'npm install x'", "ssh host 'php artisan migrate'")

    def test_harmless_handed_commands(self) -> None:
        self.start_run()
        for role in (None, "test-author", "reviewer"):
            self.check(role, "allow", "echo x | grep y", "ls | xargs wc -l", "ls | xargs", "ls | xargs -0 -n 1 grep -l x",
                       "echo 'git push' | grep push", "echo 'git push' | cat", "echo 'ls -la' | bash",
                       "echo 'git push'; ls | wc -l", "ls | xargs echo git push", "bash <(echo ls)", "ssh host uptime",
                       "ssh host", "su", "su root", 'echo "$(echo git push)"', "diff <(echo 'git push') <(ls)",
                       "bash x.sh; echo 'git push'")
        self.check("test-author", "allow", "echo tests/a.txt | xargs rm", "echo 'rm tests/a.txt' | bash")

    def test_script_nested_too_deep_to_check(self) -> None:
        self.start_run()
        cmd = "git push"
        for _ in range(8):
            cmd = f"bash -c {shlex.quote(cmd)}"
        subst = "$(" * 9 + "git push" + ")" * 9
        for role in (None, "test-author"):
            self.check(role, "deny", cmd, f"echo {subst}")

    def test_known_variables_are_checked_by_value(self) -> None:
        self.check("test-author", "allow", "for f in tests/a tests/b; do sed -i s/x/y/ $f; done",
                   'f=tests/a; echo x > "$f"', "for f in a b; do echo x > tests/${f}.txt; done")
        self.check("test-author", "deny", "for f in tests/a src/b; do sed -i s/x/y/ $f; done",
                   "f=src/a; echo x > $f", "f=tests/a; f=src/a; echo x > $f", "for f in ../src/a; do rm tests/$f; done",
                   "ls | while read f; do rm $f; done", "f=$(ls); rm $f",
                   "if true; then f=src/a; echo x > $f; fi", "f=tests/a; read f; rm $f", "f=tests/a; f+=/../../src/a; rm $f")

    def test_cd_in_a_block_may_not_happen(self) -> None:
        (self.root / "tests").mkdir()
        self.check("test-author", "deny", "if false; then cd tests; fi; echo x > a.txt",
                   "for d in; do cd tests; done; echo x > a.txt",
                   "true || mkdir -p tests/n && cd tests/n\necho x > a.txt",
                   'X="$(echo $((echo x > a.txt\n)\n)\n)"; cd tests')
        self.check("test-author", "allow", "if true; then ls; fi; cd tests; echo x > a.txt")

    def test_mkdir_for_files_in_scope(self) -> None:
        self.check("builder", "allow", "mkdir -p src/lib", "mkdir src", "mkdir -p src/app/deep")
        self.check("builder", "deny", "mkdir -p src/other", "mkdir -p src/libs", "mkdir -p vendor/pkg/x",
                   "rm -rf src/lib", "touch src/lib")
        self.check("test-author", "allow", "mkdir -p tests/a", "mkdir -p tests", "mkdir -p server/tests")
        self.check("docs-keeper", "allow", "mkdir -p docs/a/b")
        self.check("docs-keeper", "deny", "mkdir -p site/a")
        self.check("reviewer", "deny", "mkdir -p tests")

    def test_bare_redirect_is_a_write(self) -> None:
        self.check("test-author", "deny", "> src/a.txt")
        self.check("reviewer", "deny", "> notes.md")

    def test_sql_in_a_heredoc_is_still_checked(self) -> None:
        self.check("data-finder", "deny", "psql <<'EOF'\nDELETE FROM goals;\nEOF",
                   "cat <<'EOF' | psql\nDELETE FROM goals;\nEOF")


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

    def test_staging_does_not_ask_the_conductor(self) -> None:
        self.start_run()
        for cmd in ("git add new.py", "git add -A", "git stage a.py", "echo x > a.py && git add a.py",
                    "git ls-files -mo | xargs git add", "git add -N src 2>/dev/null; git diff --stat; git reset -q"):
            self.assertEqual(self.bash(None, cmd), "allow", cmd)
            self.assertEqual(self.bash("builder", cmd), "deny", cmd)
        for cmd in ("git commit -m x", "git add a.py && git commit -m x", "git ls-files -m | xargs git add; git commit -m x"):
            self.assertEqual(self.bash(None, cmd), "ask", cmd)

    def test_approval_is_not_mixed_with_writes(self) -> None:
        self.start_run()
        commit = "git add a.py && git commit -m x"
        for cmd in (f"{commit}; sed -i s/a/b/ .claude/orchestra/state.md", f"echo x > .claude/m.txt; {commit}",
                    f"{commit}\ncat > .claude/orchestra/m.txt <<'E'\nhello\nE", f"{commit}; echo x >> .git/info/exclude",
                    f"{commit}; mkdir .vscode", f"{commit}; rm notes.txt", f"{commit}; python3 build.py",
                    f"{commit}; bash -c 'echo x > .claude/a'", f"{commit}; git diff --output=.claude/a",
                    f"{commit}; echo \"$(tee .claude/a)\"", "composer require a/b; echo x > .claude/m.txt",
                    "php artisan migrate && touch .claude/x", f"{commit}; echo it's > .claude/x"):
            self.assertEqual(self.bash(None, cmd), "deny", cmd)
        for cmd in (commit, f"git checkout -b feature/1 && {commit} && git status --short | wc -l",
                    f"{commit} 2>&1 | tail -3; git log --oneline -1", "git commit -F .claude/orchestra/m.txt",
                    "if git diff --quiet; then echo none; else git commit -am x; fi",
                    "git add a.py && git commit -F - <<'E'\nAdd x -> y; rm the old one\n\nIt's done\nE",
                    "cat <<'E' | git commit -F -\nAdd x\nE", "cd server && alembic upgrade head"):
            self.assertEqual(self.bash(None, cmd), "ask", cmd)
        for cmd in ("git add a.py; git commit -m it's", "git add a.py && git push; echo it's", "ls\ngit push; echo it's"):
            self.assertEqual(self.bash(None, cmd), "deny", cmd)  # can't be parsed: every command in it still counts
        self.assertEqual(self.bash(None, "git commit -F - <<'E' | sh\ngit push\nE"), "deny")
        self.assertEqual(self.bash(None, "sed -i s/a/b/ .claude/orchestra/state.md; git status"), "allow")

    def test_no_run_no_rules_for_main_session(self) -> None:
        self.assertEqual(self.bash(None, "git push origin x"), "allow")
        self.assertEqual(self.write(None, "anything.py"), "allow")

    def test_composer_commands_only_for_the_conductor(self) -> None:
        self.start_run()
        self.assertEqual(self.bash("builder", "composer require foo/bar"), "deny")
        self.assertEqual(self.bash("tester", "composer update"), "deny")
        out = self.run_guard("PreToolUse", None, agent_type="Explore", agent_id="e-1", tool_name="Bash",
                             tool_input={"command": "composer require foo/bar"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.bash(None, "composer require foo/bar"), "ask")

    DEPENDENCY_COMMANDS = (
        "npm install x", "npm i", "npm --prefix app install x", "npm uninstall x", "npm update", "npm audit fix",
        "npm install x --frozen-lockfile", "npm install x -- --dry-run", "npm pkg set dependencies.x=1",
        "pnpm add x", "pnpm -C app remove x", "pnpm install", "yarn", "yarn add x", "yarn workspace app add x",
        "yarn --cwd app upgrade", "yarn add x --frozen-lockfile", "bun add x", "bun install",
        "pip install x", "pip3 uninstall -y x", "pip install -r requirements.txt", "python3 -m pip install x",
        ".venv/bin/pip install x", "uv add x", "uv add x --frozen", "uv lock", "uv sync", "uv pip install x",
        "poetry add x", "poetry update", "poetry lock",
        "cargo add x", "cargo rm x", "cargo update", "cargo +nightly add x", "cargo install x --locked",
        "cd app && npm install x", "bash -c 'npm install x'", "npm install x 2>&1 | tail -5")
    NOT_DEPENDENCY_COMMANDS = (
        "npm ci", "npm ls", "npm view x", "npm outdated", "npm audit", "npm run build", "npm run install-hooks",
        "npm install x --dry-run", "npm --version", "pnpm install --frozen-lockfile", "pnpm list", "yarn install --immutable",
        "yarn --frozen-lockfile", "yarn build", "yarn --version", "bun run dev", "pip list", "pip show x", "pip freeze",
        "python3 -m pip list", "uv sync --frozen", "uv lock --check", "uv run ruff check", "poetry install",
        "poetry show", "cargo build", "cargo tree", "cargo update --dry-run", "echo npm install x")

    def test_composer_options_before_the_subcommand(self) -> None:
        commands = ("composer -n require a/b", 'composer -d "$(pwd)" require a/b', "composer --working-dir=/x require a/b",
                    "composer --working-dir /x update", "composer -d app --no-ansi remove a/b",
                    "docker compose exec app composer -n install", "docker run --rm composer -n require a/b")
        for cmd in (*commands, "composer -n test"):
            self.assertEqual(self.bash("builder", cmd), "deny", cmd)
        self.start_run()
        for cmd in commands:
            self.assertEqual(self.bash(None, cmd), "ask", cmd)
        for cmd in ("composer -n show a/b", "composer -d app validate", "composer --version", "composer -n show require"):
            self.assertEqual(self.bash(None, cmd), "allow", cmd)

    def test_dependency_commands_ask_the_conductor(self) -> None:
        self.assertEqual(self.bash(None, "npm install x"), "allow")  # no run, no rules
        self.start_run()
        for want, cmds in (("ask", self.DEPENDENCY_COMMANDS), ("allow", self.NOT_DEPENDENCY_COMMANDS)):
            for cmd in cmds:
                with self.subTest(cmd=cmd):
                    self.assertEqual(self.bash(None, cmd), want)
        for cmd in ("npm test", "yarn test", "cargo test"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash("tester", cmd), "allow")
        self.assertEqual(self.bash(None, "npm install x && echo x > .claude/x"), "deny")  # not on its own

    def test_dependency_commands_only_for_the_conductor(self) -> None:
        self.start_run()
        for cmd in ("npm install x", "pip install x", "cargo add x", "yarn"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash("builder", cmd), "deny")
                self.assertEqual(self.bash("tester", cmd), "deny")
                out = self.run_guard("PreToolUse", None, agent_type="Explore", agent_id="e-1",
                                     tool_name="Bash", tool_input={"command": cmd})
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.bash("builder", "npm run build"), "allow")

    def test_dependency_files_ask_the_conductor(self) -> None:
        (self.root / ".claude" / "orchestra-owners").write_text("** builder-1\n")  # owns every path
        self.start_run()
        for rel in ("package.json", "app/package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
                    "bun.lock", "requirements.txt", "requirements-dev.txt", "requirements/base.txt",
                    "pyproject.toml", "poetry.lock", "uv.lock", "Pipfile", "Cargo.toml", "crates/a/Cargo.toml",
                    "Cargo.lock"):
            with self.subTest(rel=rel):
                self.assertEqual(self.write(None, rel), "ask")
                self.assertEqual(self.bash(None, f"sed -i 's/a/b/' {rel}"), "ask")
                self.assertEqual(self.write("builder", rel), "deny")
                self.assertEqual(self.bash("builder", f"echo x > {rel}"), "deny")
        for rel in ("src/package.py", "docs/requirements.md", "tsconfig.json"):
            with self.subTest(rel=rel):
                self.assertEqual(self.write(None, rel), "allow")

    def test_other_agents_do_not_change_git_state(self) -> None:
        self.start_run()
        for cmd in ("git config core.hooksPath x", "git reset --hard", "git stash", "git checkout main"):
            with self.subTest(cmd=cmd):
                out = self.run_guard("PreToolUse", None, agent_type="Explore", agent_id="e-1",
                                     tool_name="Bash", tool_input={"command": cmd})
                self.assertEqual(out.get("hookSpecificOutput", {}).get("permissionDecision"), "deny")

    def test_conductor_agent_session_is_the_conductor(self) -> None:
        self.start_run()
        short = self.run_guard("PreToolUse", None, tool_name="Bash", agent_type="conductor",
                               tool_input={"command": "git commit -m x"})
        self.assertEqual(short["hookSpecificOutput"]["permissionDecision"], "ask")
        main = {"agent_type": "orchestra:conductor"}
        out = self.run_guard("PreToolUse", None, tool_name="Bash",
                             tool_input={"command": "git commit -m x"}, **main)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask")
        out = self.run_guard("PreToolUse", None, tool_name="Write",
                             tool_input={"file_path": str(self.root / "CLAUDE.md"), "content": "x"}, **main)
        self.assertEqual(out.get("hookSpecificOutput", {}).get("permissionDecision", "allow"), "allow")

    def test_subagent_cannot_claim_to_be_the_conductor(self) -> None:
        self.start_run()
        sub = {"agent_type": "orchestra:conductor", "agent_id": "a-1"}
        out = self.run_guard("PreToolUse", None, tool_name="Bash",
                             tool_input={"command": "git commit -m x"}, **sub)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        out = self.run_guard("PreToolUse", None, tool_name="Write",
                             tool_input={"file_path": str(self.root / "CLAUDE.md"), "content": "x"}, **sub)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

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

    def test_replace_in_a_select_is_no_write(self) -> None:
        for sql, want in (("SELECT REPLACE(name,'a','b') FROM t", "allow"), ("select replace (name, 'a', 'b') from t", "allow"),
                          ("REPLACE INTO t VALUES (1)", "deny"), ("REPLACE t VALUES (1)", "deny"),
                          ("SELECT REPLACE(a,'b','c') FROM t; DELETE FROM t", "deny"),
                          ("WITH x AS (SELECT 1) DELETE FROM t", "deny"), ("UPDATE t SET a = REPLACE(a,'b','c')", "deny"),
                          ("SELECT * INTO OUTFILE '/tmp/a' FROM t", "deny"), ("SELECT a FROM t INTO DUMPFILE '/tmp/a'", "deny")):
            for into in ("", "docker compose exec db "):
                self.assertEqual(self.bash("data-finder", f'{into}mysql -e "{sql}"'), want, into + sql)


class NeedlessDenials(GuardCase):
    """Everyday work that is allowed, next to the real writes that stay denied."""

    WRITERS = ("planner", "test-author", "builder", "tester", "debugger", "docs-keeper")
    READERS = ("scout", "reviewer", "auditor", "data-finder", "scribe", "assessor")

    def check(self, role: str | None, want: str, *cmds: str) -> None:
        for cmd in cmds:
            with self.subTest(role=role, cmd=cmd):
                self.assertEqual(self.bash(role, cmd), want)

    def test_every_specialist_may_use_a_scratch_folder(self) -> None:
        for role in self.WRITERS + self.READERS:
            self.check(role, "allow", "git log > /tmp/x", "mkdir -p /tmp/x")
        self.check("scout", "allow", "git log | tee -a /tmp/x/log.txt", "touch /tmp/x", "git log >> /tmp/x 2>&1",
                   "mkdir -p /tmp/x && git log > /tmp/x/log.txt && grep -c fix /tmp/x/log.txt")

    def test_only_new_files_in_the_scratch_folder(self) -> None:
        for role in ("scout", "builder"):
            self.check(role, "deny", "rm -rf /tmp/x", "mv README.md /tmp/x", "cp README.md /tmp/x", "ln -s / /tmp/x",
                       "sed -i s/a/b/ /tmp/x", "tar xf a.tar -C /tmp/x", "find /tmp/x -delete", "cp README.md /tmp/x > /tmp/log",
                       "echo x > /tmp", "echo x > /tmpfoo/x", "echo x > /tmp/../etc/x", "echo x > /tmp/$X", "echo x > ~/.bashrc",
                       "tee /tmp/{a,../etc/x}", "echo x > /tmp/.git/hooks/pre-commit", "echo x > /tmp/a /etc/x > /etc/x",
                       "docker compose exec app sh -c 'echo x > /tmp/a'")
            self.assertEqual(self.write(role, "/tmp/x"), "deny")

    def test_the_project_is_no_scratch_folder(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as folder:
            Path(folder, "link").symlink_to(self.root)
            Path(folder, "etc").symlink_to("/etc")
            Path(folder, "other", ".git").mkdir(parents=True)
            for role in ("scout", "builder"):
                self.check(role, "deny", f"echo x > {self.root}/composer.json", f"echo x > {folder}/link/composer.json",
                           f"echo x > {folder}/etc/x", f"echo x > {folder}/other/src/a.py")

    def test_nothing_runs_from_the_scratch_folder(self) -> None:
        for role in ("scout", "builder", "tester"):
            self.check(role, "deny", "bash /tmp/x.sh", "echo 'rm -rf src' > /tmp/x.sh && bash /tmp/x.sh", "/tmp/x.sh", ". /tmp/x.sh",
                       "bash -x /tmp/x.sh", "cd /tmp && bash x.sh", "cd /tmp && ./x.sh", "bash < /tmp/x.sh", "cat /tmp/x.sh | bash",
                       "bash <(cat /tmp/x.sh)", 'eval "$(cat /tmp/x.sh)"', "bash -c '. /tmp/x.sh'", "python3 /tmp/x.py",
                       "python3 < /tmp/x.py", "php -d memory_limit=-1 /tmp/x.php", "make -f /tmp/Makefile", "awk -f /tmp/x README.md",
                       "sed -n -f /tmp/x README.md", "cat /tmp/x | xargs -I{} sh -c '{}'", "xargs -a /tmp/x sh -c",
                       "timeout 5 bash /tmp/x.sh", "find . -exec sh /tmp/x.sh ';'", "F=/tmp/x.sh; bash $F", "cd /tmp && cat x.sh | bash",
                       "dd if=/tmp/x.sh | sh", "make -C /tmp/x", "cd /tmp/x && make", "cd /tmp/x && npm run a", "npm --prefix /tmp/x run a",
                       "npm --prefix=/tmp/x run a", "bash --rcfile /tmp/x -i", "nohup bash /tmp/x.sh > /tmp/log")
        self.check("scout", "allow", "cat /tmp/x", "grep a /tmp/x", "awk '{print $1}' /tmp/x", "python3 -m json.tool /tmp/x.json",
                   "python3 -m json.tool < /tmp/x.json", "python3 tools/report.py /tmp/x.json", "bash tools/lint.sh > /tmp/out.txt",
                   "cat /tmp/files.txt | xargs grep fix", "bash -c 'git log > /tmp/x'",
                   "npm run lint -- -o /tmp/x.txt", "make lint > /tmp/x.txt", "timeout 5 grep bash /tmp/x", "find /tmp/x -name '*.txt'",
                   "bash tools/lint.sh | tee /tmp/out.txt", "cat /tmp/x.json | python3 tools/report.py")

    def test_a_scratch_file_is_only_read_by_the_command_that_writes_it(self) -> None:
        for role in ("scout", "builder"):
            self.check(role, "deny", *(f"echo x > /tmp/x.sh && {use}" for use in (
                "uv run /tmp/x.sh", "npx tsx /tmp/x.sh", "crontab /tmp/x.sh", "ssh h < /tmp/x.sh", "nice -n 5 bash /tmp/x.sh",
                "git -c core.pager='sh /tmp/x.sh' log", "while read l; do $l; done < /tmp/x.sh", "cat /tmp/x.sh | ts-node",
                "cat /tmp/x.sh | while read l; do $l; done", 'bash -c "$(cat /tmp/x.sh)"', "for l in $(cat /tmp/x.sh); do $l; done",
                "cd /tmp && uv run x.sh", "awk 'BEGIN{system(\"sh /tmp/x.sh\")}'", "find /tmp/x.sh -exec {} ';'")),
                "F=/tmp/x.sh; echo x > $F; $F", "echo x | tee /tmp/x.sh | ts-node", "bash -c \"$(cat /tmp/x.sh)\"")
        self.check("scout", "allow", "npm run build > /tmp/x 2>&1; tail -n 20 /tmp/x", "git log | tee /tmp/x | tail -n 5",
                   "git log > /tmp/x && git status", "git log > /tmp/x; grep fix /tmp/x | sort | uniq -c", "find /tmp/x -name a | wc -l")

    def test_after_a_scratch_file_is_written_only_readers_follow(self) -> None:
        for role in ("scout", "builder"):
            self.check(role, "deny", *(f"echo x > /tmp/x.sh && {use}" for use in (
                "bash //tmp/x.sh", "bash /t*/x.sh", "bash /{tmp,x}/x.sh", "ruby -I/tmp -rx -e 1", "env -C / bash tmp/x.sh",
                "bash /private/tmp/x.sh", "BASH_ENV=/tmp/x.sh bash -c true", "PYTHONPATH=/tmp python3 -m x",
                "NODE_OPTIONS='--require /tmp/x.sh' node tools/a.js", "sed -n '1e bash /tmp/x.sh' README.md", "sed 's/$//e' /tmp/x.sh",
                "rg --pre bash a /tmp/x.sh", "sort --compress-program=/tmp/x.sh README.md", "D=/t; bash ${D}mp/x.sh", "npm test",
                "LD_PRELOAD=/tmp/x.sh cat a", "find / -name x.sh -exec bash {} ';'", "git -c core.pager=x log", "./cat a")),
                "for i in 1 2; do bash $D/x.sh; echo x > /tmp/x.sh; done", "bash $D/x.sh & echo x > /tmp/x.sh",
                "cat() { bash $D/x.sh; }; echo x > /tmp/x.sh; cat a", "trap 'bash $D/x.sh' EXIT; echo x > /tmp/x.sh",
                "alias cat='bash $D/x.sh'; echo x > /tmp/x.sh; cat a", "bash //tmp/x.sh | tee /tmp/x.sh", "uv run /tmp/x.sh | tee /tmp/x.sh",
                "bash -c 'echo x > /tmp/x.sh'; bash $D/x.sh", "echo x > /tmp/x.sh; echo $(bash $D/x.sh)",
                "PATH=$D:$PATH; echo x > /tmp/cat; cat a", "bash -c 'echo x > /tmp/x.sh'; bash $D/x.sh > /tmp/y")
        self.check("scout", "allow", "php artisan route:list | tee /tmp/r.txt", "php artisan route:list > /tmp/r.txt; tail /tmp/r.txt",
                   "php artisan about; cat /tmp/r.txt", "cat /tmp/r.txt; php --version", "git log > /tmp/x; sed -n 1,20p /tmp/x",
                   "git log > /tmp/x || true; wc -l /tmp/x", "npm run build 2>&1 | tee /tmp/x | grep -i error",
                   "npx eslint $(git diff --name-only) > /tmp/x")

    def test_words_in_sql_values_and_show_create(self) -> None:
        for sql in ("SELECT id FROM t WHERE status='update'", "SELECT id FROM t WHERE a IN ('delete', 'it''s create')",
                    "SHOW CREATE TABLE t", "show create view v", "SELECT 1; SHOW CREATE TABLE t",
                    "SHOW CREATE TABLE t\\G", "SELECT count(*), max(id) FROM t WHERE lower(a) = 'update'"):
            for into in ("", "docker compose exec db "):
                self.check("data-finder", "allow", f'{into}mysql -e "{sql}"', f'{into}mysql -uroot -Ne "{sql}"')
        self.check("data-finder", "allow", "mysql -e 'SELECT id FROM t WHERE status=\"update\"'",
                   """psql --command="SELECT id FROM t WHERE a='drop'" """, """sqlite3 a.db "SELECT id FROM t WHERE a='drop'" """)

    def test_real_sql_writes_stay_denied(self) -> None:
        for sql in ("SELECT 'a'; DELETE FROM t", "UPDATE t SET a='x'", "SHOW CREATE TABLE t; DROP TABLE t", "CREATE TABLE x AS SELECT 'a'",
                    "SELECT 1 AS a CREATE TABLE t", "SELECT 1 -- '\n; DELETE FROM t; -- '", "SELECT 1 # '\n; DELETE FROM t; # '",
                    "SELECT 1 /* ' */; DELETE FROM t; SELECT ' '", "PREPARE s FROM 'DELETE FROM t'; EXECUTE s",
                    "SELECT dblink_exec('x', 'DELETE FROM t')", "SELECT query_to_xml('DELETE FROM t RETURNING *', true, true, '')",
                    "DO 'BEGIN DELETE FROM t; END'", "SELECT 1 AS [a']; DELETE FROM t; SELECT 1 AS [']",
                    "SELECT cron.schedule('* * * * *', 'DELETE FROM t')", "SELECT run ('DELETE' || ' FROM t')",
                    "WITH a AS (SELECT run_it('DROP TABLE t')) SELECT 1", "SELECT 'a; DELETE FROM t"):
            self.check("data-finder", "deny", f'mysql -e "{sql}"')
        self.check("data-finder", "deny", "mysql -e 'UPDATE t SET a=1'", "bash -c \"mysql -e 'UPDATE t SET a=1'\"",
                   "docker compose exec db sh -c \"mysql -e 'DELETE FROM t'\"", "ssh h \"mysql -e 'DELETE FROM t'\"",
                   "echo \"UPDATE t SET a='x'\" | mysql", "mysql <<< \"DELETE FROM t WHERE a='x'\"",
                   """psql -c "SELECT '\\'; DELETE FROM t; --'" """, """mysql -e 'SELECT "\'"'"'"; DELETE FROM t; SELECT "\'"'"'"' """,
                   """mysql -e "SELECT 'x'" -e "DELETE FROM t" """, """psql -c "SELECT \\$\\$ ' \\$\\$; DELETE FROM t; SELECT ' '" """)

    def test_where_tests_are_written(self) -> None:
        for path in ("spec/a_spec.rb", "spec/factories/users.rb", "src/a.test.ts", "src/a.spec.jsx", "src/__tests__/a.ts",
                     "pkg/a_test.go", "cypress/e2e/a.cy.ts", "database/factories/F.php"):
            self.assertEqual(self.write("test-author", path), "allow", path)
        for path in ("src/a.ts", ".env.test.local", "config/app.test.php", "src/test.go", "spec/openapi.yaml", "spec/v1/swagger.json",
                     "spec/openapi/paths.yaml", "spec/OpenAPI.yaml", "spec/v1/Swagger.json", "database/seeders/S.php", "cypress/package.json", "spec/dummy/db/migrations/1.rb",
                     "vendor/a/src/a.test.ts", ".claude/orchestra/a.test.ts"):
            self.assertEqual(self.write("test-author", path), "deny", path)
        for role in ("builder", "tester", "docs-keeper", "scout"):
            self.assertEqual(self.write(role, "lib/a.test.ts"), "deny", role)
        self.check("test-author", "deny", "mkdir -p src/new", "mkdir ../x", "mkdir -p ~/x", "mkdir CLAUDE.md")
        self.check("test-author", "allow", "mkdir -p src/__tests__/a", "mkdir -p spec/models", "mkdir -p database/factories/a")

    def test_where_docs_are_written(self) -> None:
        for path in ("README.md", "CHANGELOG.md", "docs/openapi.yaml", "docs/api/openapi.json"):
            self.assertEqual(self.write("docs-keeper", path), "allow", path)
        for path in ("CLAUDE.md", "src/README.md", "docs/conf.py", "docs/package.json", "docs/values.yaml", "openapi.yaml"):
            self.assertEqual(self.write("docs-keeper", path), "deny", path)


class LostWork(GuardCase):
    """The user is asked before work is thrown away or a pull request is opened."""

    DISCARDS = ("git reset --hard", "git reset --hard HEAD~1", "git reset --merge", "git clean -fd", "git clean -xdf", "git clean -f -e node",
                "git checkout -- .", "git checkout .", "git checkout HEAD -- src/a.py", "git checkout -f main", "git checkout src/app/x.py",
                "git checkout HEAD src/app", "git restore .", "git restore -SW .", "git switch -f main", "git switch --discard-changes main",
                "git -C . reset --hard", "bash -c 'git reset --hard'", "git branch -D x", "git branch -d --force x", "git branch -df x",
                "git checkout :/", "git checkout '*.py'", "git checkout HEAD src/deleted.py", "git clean -f -e -n")
    PUBLISHES = ("gh pr create", "gh pr create --fill", "gh pr new", "gh -R a/b pr create", "gh pr -R a/b create", "gh pr create --body --dry-run")
    FREE = ("git stash", "git stash -u", "git stash pop", "git switch -c x", "git switch main", "git fetch", "git checkout main",
            "git checkout -b src", "git reset", "git reset --soft HEAD~1", "git reset -- a", "git clean -n", "git clean -fdn",
            "git clean --dry-run -fd", "git restore --staged .", "git branch", "git branch -d x", "git branch --list", "gh pr list",
            "gh pr view 1", "gh pr create --dry-run", "gh pr create --fill --dry-run", "gh pr comment 1 --body 'use gh pr create'",
            "gh issue create --title 'the pr create flow'", "git checkout -b x origin/main", "git checkout -t origin/x", "echo 'git reset --hard'")

    def setUp(self) -> None:
        super().setUp()
        (self.root / "src" / "app").mkdir(parents=True)
        (self.root / "src" / "app" / "x.py").touch()

    def test_the_conductor_asks_during_a_run(self) -> None:
        for cmd in self.DISCARDS + self.PUBLISHES + self.FREE:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash(None, cmd), "allow")
        self.start_run()
        for want, cmds in (("ask", self.DISCARDS + self.PUBLISHES), ("allow", self.FREE)):
            for cmd in cmds:
                with self.subTest(cmd=cmd):
                    self.assertEqual(self.bash(None, cmd), want)

    def test_other_agents_may_not(self) -> None:
        self.start_run()
        for role in ("builder", "scout"):
            for cmd in self.DISCARDS + self.PUBLISHES:
                with self.subTest(role=role, cmd=cmd):
                    self.assertEqual(self.bash(role, cmd), "deny")
            self.assertEqual(self.bash(role, "git branch --list"), "allow")


class Registration(GuardCase):
    """Agents that aren't orchestra's, during a run: registered ones get their guards, others are read-only."""

    WRITER = {"role": "query-optimizer", "guards": {"scoped-writer": {"paths": ["src/db/**"]}}}
    READER = {"role": "query-optimizer", "guards": {"read-only": {}}}

    def setUp(self) -> None:
        super().setUp()
        self.start_run()
        self.folder = self.root / ".claude" / "orchestra"
        self.transcript = self.root / "claude" / "session.jsonl"

    def register(self, **agents: object) -> None:
        (self.folder / "agents.json").write_text(json.dumps(agents))

    def start(self, call: str, brief: str = "Registration: perf-1\nTask", kind: str = "general-purpose",
              **extra: object) -> str:
        """The conductor calls the Agent tool. Returns the reason if that is denied."""
        out = self.run_guard("PreToolUse", tool_name="Agent", tool_use_id=call,
                             tool_input={"subagent_type": kind, "prompt": brief}, **extra)
        decision = out.get("hookSpecificOutput", {})
        self.assertIn(decision.get("permissionDecision"), (None, "deny"))
        return str(decision.get("permissionDecisionReason", ""))

    def begin(self, agent: str, call: str) -> None:
        """Claude Code starts the agent of that call: it writes this file before the agent's first tool call."""
        folder = self.transcript.with_suffix("") / "subagents"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"agent-{agent}.meta.json").write_text(json.dumps({"toolUseId": call}))

    def as_agent(self, agent: str, event: str = "PreToolUse", kind: str = "general-purpose", **data: object) -> dict:
        return self.run_guard(event, agent_id=agent, agent_type=kind, transcript_path=str(self.transcript), **data)

    def does(self, agent: str, tool: str, **ti: object) -> str:
        out = self.as_agent(agent, tool_name=tool, tool_input=ti)
        return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

    def writes(self, agent: str, rel: str) -> str:
        return self.does(agent, "Write", file_path=str(self.root / rel), content="x")

    def test_a_registered_agent_gets_its_guards(self) -> None:
        self.register(**{"perf-1": self.WRITER})
        self.assertEqual(self.start("t1"), "")
        self.begin("a1", "t1")
        self.assertEqual(self.writes("a1", "src/db/q.py"), "allow")
        self.assertEqual(self.does("a1", "Bash", command="echo x > src/db/q.py"), "allow")
        self.assertEqual(self.writes("a1", "src/api.py"), "deny")
        for command in ("pytest", "git commit -m x", "npm install x", "docker push x", "php artisan migrate"):
            self.assertEqual(self.does("a1", "Bash", command=command), "deny", command)

    def test_agents_that_run_together_keep_their_own_guards(self) -> None:
        self.register(**{"perf-1": self.WRITER, "perf-2": self.READER,
                         "perf-3": {"role": "bench", "guards": {"test-runner": {}}}})
        for n in (1, 2, 3):
            self.assertEqual(self.start(f"t{n}", f"Registration: perf-{n}\nTask"), "")
        for n in (3, 1, 2):  # they start in another order
            self.begin(f"a{n}", f"t{n}")
        for _ in range(2):  # the second time as after a resume
            self.assertEqual([self.writes(f"a{n}", "src/db/q.py") for n in (1, 2, 3)], ["allow", "deny", "deny"])
            self.assertEqual([self.does(f"a{n}", "Bash", command="pytest") for n in (1, 2, 3)], ["deny", "deny", "allow"])
            self.run_guard("PostToolUse", agent_id="a3", agent_type="x", tool_name="Bash", tool_input={"command": "pytest"})

    def test_a_running_agent_keeps_the_guards_it_started_with(self) -> None:
        self.register(**{"perf-1": self.READER})
        self.start("t1")
        self.begin("a1", "t1")
        self.register(**{"perf-1": self.WRITER})
        self.assertEqual(self.writes("a1", "src/db/q.py"), "deny")

    def test_a_refused_start_blocks_nobody(self) -> None:
        self.register(**{"perf-1": self.WRITER})
        self.assertEqual(self.start("t1"), "")  # the user says no: no agent starts for t1
        self.assertEqual(self.start("t2"), "")
        self.begin("a2", "t2")
        self.assertEqual(self.writes("a2", "src/db/q.py"), "allow")

    def test_unregistered_agents_are_read_only(self) -> None:
        self.assertEqual(self.start("t1", "Just look"), "")
        self.begin("a1", "t1")
        for agent in ("a1", "no-file"):
            self.assertEqual(self.writes(agent, "src/a.py"), "deny")
            for command in ("echo x > a", "rm a", "sed -i s/a/b/ a", "pytest", "psql -c 'delete from a'"):
                self.assertEqual(self.does(agent, "Bash", command=command), "deny", command)
            self.assertEqual(self.does(agent, "Bash", command="grep -rn x src | head 2>/dev/null"), "allow")

    def test_every_agent_ends_with_a_deciding_check(self) -> None:
        self.register(**{"perf-1": self.WRITER})
        self.start("t1")
        self.begin("a1", "t1")
        for agent in ("a1", "no-file"):
            out = self.as_agent(agent, "SubagentStop", last_assistant_message="All done.")
            self.assertEqual(out.get("decision"), "block", agent)
            self.assertEqual(self.does(agent, "SubagentHandback", message="Result: done"), "deny", agent)

    def test_a_designed_agent_has_only_its_registered_guards(self) -> None:
        def write(agent: str, kind: str, rel: str) -> str:
            out = self.as_agent(agent, kind=kind, tool_name="Write", tool_input={"file_path": str(self.root / rel)})
            return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

        writer = "orchestra:specialist-writer"
        self.register(**{"perf-1": self.WRITER})
        self.assertEqual(self.start("t1", kind=writer), "")
        self.assertEqual(self.start("t2", "Task", writer), "")  # without a registration
        self.begin("a1", "t1")
        self.begin("a2", "t2")
        self.assertEqual(write("a1", writer, "src/db/q.py"), "allow")
        self.assertEqual(write("a1", writer, "src/api.py"), "deny")
        self.assertEqual(write("a2", writer, "src/db/q.py"), "deny")

        (self.folder / "run.json").unlink()  # outside a run nothing is registered, so both only read
        for agent, kind in (("a1", writer), ("a2", "orchestra:specialist-reader"), ("a3", "specialist-writer")):
            self.assertEqual(write(agent, kind, "src/db/q.py"), "deny", kind)
            out = self.as_agent(agent, "SubagentStop", kind, last_assistant_message="All done.")
            self.assertEqual(out.get("decision"), "block", kind)
        self.assertEqual(write("a4", "orchestra:conductor", "a.py"), "allow")  # as before

    def test_bad_registrations_are_denied_with_a_reason(self) -> None:
        (self.root / ".claude" / "orchestra-owners").write_text("src/api/** builder-1 T1\n")
        def writer(*paths: object) -> dict:
            return {"role": "x", "guards": {"scoped-writer": {"paths": list(paths)}}}
        bad = {
            "no entry": ({}, "no entry"),
            "no guards": ({"perf-1": {"role": "x"}}, "guards"),
            "no role": ({"perf-1": {"guards": {"read-only": {}}}}, "role"),
            "the conductor's role": ({"perf-1": {"role": "conductor", "guards": {"read-only": {}}}}, "role"),
            "a preset's role": ({"perf-1": {"role": "builder", "guards": {"read-only": {}}}}, "role"),
            "unknown guard": ({"perf-1": {"role": "x", "guards": {"read-onyl": {}}}}, "read-onyl"),
            "conflict": ({"perf-1": {"role": "x", "guards": {"read-only": {}, "scoped-writer": {"paths": ["a"]}}}}, "conflict"),
            "no paths": ({"perf-1": {"role": "x", "guards": {"scoped-writer": {}}}}, "paths"),
            "judging": ({"perf-1": {"role": "x", "guards": {"judge": {}}}}, "judge"),
            "owned": ({"perf-1": {"role": "x", "guards": {"scoped-writer": {"paths": ["a"], "owned": True}}}}, "owned"),
            "outside": ({"perf-1": writer("../other/**")}, "../other"),
            "absolute": ({"perf-1": writer("/etc/**")}, "/etc"),
            "not text": ({"perf-1": writer(1)}, "paths"),
            "sensitive": ({"perf-1": writer("package.json")}, "package.json"),
            "run files": ({"perf-1": writer(".claude/orchestra/**")}, ".claude/orchestra"),
            "a builder's": ({"perf-1": writer("src/**")}, "builder-1"),
            "another agent's": ({"perf-1": writer("lib/*.py"), "perf-2": writer("lib/a*")}, "perf-2"),
        }
        for name, (agents, reason) in bad.items():
            with self.subTest(name):
                self.register(**agents)
                self.assertIn(reason, self.start("t1"))
        (self.folder / "agents.json").write_text("{")
        self.assertIn("agents.json", self.start("t1"))
        (self.folder / "agents.json").unlink()
        self.assertIn("agents.json", self.start("t1"))
        self.begin("a1", "t1")
        self.assertEqual(self.writes("a1", "src/api/a.py"), "deny")

    def test_paths_beside_another_agents_are_fine(self) -> None:
        (self.root / ".claude" / "orchestra-owners").write_text("src/api/** builder-1 T1\nweb/*.ts builder-2 T2\n")
        self.register(**{"perf-1": {"role": "x", "guards": {"scoped-writer": {"paths": ["src/db/**", "web/*.js"]}}},
                         "perf-2": {"role": "x", "guards": {"scoped-writer": {"paths": ["lib/", "web/x/*.ts"]}}}})
        self.assertEqual(self.start("t1"), "")

    def test_presets_need_no_registration(self) -> None:
        self.register(**{"perf-1": self.READER})
        self.assertEqual(self.start("t1", "Task", "orchestra:builder"), "")
        self.assertIn("builder", self.start("t2", kind="orchestra:builder"))

    def test_only_the_conductor_starts_agents_that_may_do_more(self) -> None:
        self.register(**{"perf-1": self.WRITER})
        caller = {"agent_id": "a1", "agent_type": "general-purpose"}
        self.assertIn("conductor", self.start("t1", **caller))
        self.assertIn("conductor", self.start("t2", "Task", "orchestra:builder", **caller))
        self.assertIn("conductor", self.start("t3", "Task", "orchestra:builder", agent_id="a2", agent_type="orchestra:scout"))
        for kind in ("Orchestra:Builder", "ORCHESTRA:BUILDER", "Builder", " orchestra:builder ", "orchestra: Test Author",
                     "test_author", "testAuthor"):  # Claude Code ignores case and separators
            self.assertIn("conductor", self.start("t5", "Task", kind, **caller), kind)
        self.assertEqual(self.start("t4", "Just look", **caller), "")  # it will be read-only

    def test_a_misspelled_registration_line_is_denied(self) -> None:
        self.register(**{"perf-1": self.WRITER})
        for line in ("registration: perf-1", "**Registration:** perf-1", "Registration: perf-1 please", "Registration:"):
            self.assertIn("Registration: <name>", self.start("t1", f"{line}\nTask"), line)
        self.assertEqual(self.start("t1", "Registration: perf-1\r\nTask"), "")
        self.assertEqual(self.start("t1", "Read the docs.\nregistration: how does it work?"), "")

    def test_claude_codes_own_agents_need_no_check(self) -> None:
        # In a session started with --agent conductor they carry the conductor's name.
        for kind in ("orchestra:conductor", "conductor"):
            self.assertEqual(self.as_agent("i1", "SubagentStop", kind, last_assistant_message="Run the tests next"), {})
            self.begin("a1", "t1")  # but one that was started with the Agent tool isn't one of those
            out = self.as_agent("a1", "SubagentStop", kind, last_assistant_message="All done.")
            self.assertEqual(out.get("decision"), "block")
            self.assertEqual(self.as_agent("i1", kind=kind, tool_name="Bash", tool_input={"command": "rm a"})
                             ["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.run_guard("SubagentStop", agent_id="i1", last_assistant_message="Hi"), {})

    def test_an_agent_without_a_type_is_not_the_conductor(self) -> None:
        out = self.run_guard("PreToolUse", agent_id="a1", tool_name="Bash", tool_input={"command": "echo x > a"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_nothing_is_checked_outside_a_run(self) -> None:
        (self.folder / "run.json").unlink()
        self.assertEqual(self.start("t1"), "")
        self.assertEqual(self.writes("a1", "src/a.py"), "allow")
        self.assertEqual(self.as_agent("a1", "SubagentStop", last_assistant_message="All done."), {})

    def test_project_scopes_do_not_loosen_a_registered_agent(self) -> None:
        (self.root / ".claude" / "orchestra.json").write_text(json.dumps(
            {"scopes": {"query-optimizer": ["**"], "perf-1": ["**"], "other": ["**"]}}))
        self.register(**{"perf-1": self.WRITER})
        self.start("t1")
        self.begin("a1", "t1")
        self.assertEqual(self.writes("a1", "src/a.py"), "deny")
        self.assertEqual(self.writes("a2", "src/a.py"), "deny")

    def test_the_log_shows_a_registered_agents_role(self) -> None:
        self.register(**{"perf-1": self.WRITER})
        self.start("t1")
        self.begin("a1", "t1")
        self.as_agent("a1", "SubagentStop", last_assistant_message="Result: done\nDeciding check: ls → a")
        self.as_agent("a2", "SubagentStop", last_assistant_message="Result: done\nDeciding check: ls → a")
        events = [json.loads(line) for line in (self.folder / "log.jsonl").read_text().splitlines()]
        self.assertEqual([e["role"] for e in events], ["query-optimizer", "other:general-purpose"])

    def test_saved_flows_are_the_conductors(self) -> None:
        (self.root / ".claude" / "orchestra-owners").unlink()
        self.register(**{"perf-1": {"role": "x", "guards": {"scoped-writer": {"paths": ["**"]}}}})
        self.assertEqual(self.start("t1"), "")
        self.begin("a1", "t1")
        for rel in (".claude/orchestra-flows/a.json", ".claude/orchestra/agents.json", ".claude/orchestra/registered.jsonl"):
            self.assertEqual(self.writes("a1", rel), "deny", rel)
            self.assertEqual(self.write(None, rel), "allow", rel)


class Scores(GuardCase):
    def setUp(self) -> None:
        super().setUp()
        self.start_run()
        self.folder = self.root / ".claude" / "orchestra"
        self.run_guard("SubagentStart", "builder", agent_id="b1")

    def report(self, weight: object = 20, fault: str = "agent", assessed: str = "b1") -> str:
        return f"Result: done\nAssessed: {assessed}\nFault: {fault}\nWeight: {weight}\nDeciding check: ls → a"

    def assess(self, *weight: object, by: str = "j1", role: str = "assessor", **report: str) -> dict:
        return self.run_guard("SubagentStop", role, agent_id=by, last_assistant_message=self.report(*weight, **report))

    def scores(self) -> str:
        out = subprocess.run([sys.executable, str(GUARD), "--scores"], capture_output=True, text=True, check=True,
                             env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)})
        return " ".join(out.stdout.split())

    def message(self, to: str) -> str:
        return self.decision(None, "SendMessage", to=to, message="x")

    def config(self, **cfg: object) -> None:
        (self.root / ".claude" / "orchestra.json").write_text(json.dumps(cfg))

    def test_an_agent_starts_at_100_and_loses_the_weight_of_each_mistake(self) -> None:
        self.assertIn("No mistakes", self.scores())
        self.assertEqual(self.assess(8), {})
        self.assertIn("b1 builder 92 1 keep", self.scores())
        self.assess(12, by="j2")
        self.assertIn("b1 builder 80 2 keep", self.scores())
        self.assertEqual(self.message("b1"), "allow")

    def test_under_the_bar_the_agent_is_replaced(self) -> None:
        self.assess(25)
        self.assertIn("b1 builder 75 1 keep", self.scores())  # at the bar isn't under it
        self.assess(1, by="j2")
        self.assertIn("b1 builder 74 2 replace", self.scores())
        self.assertEqual(self.message("b1"), "deny")
        self.assertEqual(self.message("b2"), "allow")

    def test_one_heavy_mistake_is_enough(self) -> None:
        self.assess(70)
        self.assess(70, by="j2")
        self.assertIn("b1 builder 0 2 replace", self.scores())

    def test_a_fault_in_the_brief_or_the_plan_costs_nothing(self) -> None:
        for n, fault in enumerate(("brief", "plan")):
            self.assess(90, fault=fault, by=f"j{n}")
        self.assertIn("No mistakes", self.scores())
        self.assertEqual(self.message("b1"), "allow")

    def test_the_bar_is_a_project_setting(self) -> None:
        self.assess(30)
        for bar, verdict in ((75, "replace"), (70, "keep"), (71, "replace"), (0, "keep"), (100, "replace")):
            with self.subTest(bar=bar):
                self.config(score_bar=bar)
                self.assertIn(f"70 1 {verdict}", self.scores())
                self.assertEqual(self.message("b1"), "deny" if verdict == "replace" else "allow")
        for bar in ("60", -1, 101, True, None, [60]):
            with self.subTest(bar=bar):
                self.config(score_bar=bar)
                self.assertIn("score_bar", self.scores())
                self.assertIn("70 1 replace", self.scores())

    def test_an_assessment_must_be_complete(self) -> None:
        bad = [self.report(w) for w in ("", 0, 101, "high", -5)]
        bad += [self.report(w) for w in ("<1 to 100>", "<34>")]
        bad += [self.report(fault=f) for f in ("agent | brief | plan", "agent | **brief** | plan")]
        bad += [self.report(fault="unknown"), self.report(assessed="b9"), "Result: done\nDeciding check: ls → a"]
        for n, msg in enumerate(bad):
            with self.subTest(msg=msg):
                stop = {"agent_id": f"j{n}", "last_assistant_message": msg}
                self.assertEqual(self.run_guard("SubagentStop", "assessor", **stop).get("decision"), "block")
                self.assertEqual(self.run_guard("SubagentStop", "assessor", stop_hook_active=True, **stop), {})
        self.assertIn("No mistakes", self.scores())

    def test_only_an_assessor_can_change_a_score(self) -> None:
        self.assess(90, role="builder", by="b2")
        self.assess(90, role="reviewer", by="r1")
        self.assertIn("No mistakes", self.scores())

    def test_an_assessor_that_reports_again_corrects_itself(self) -> None:
        self.assess(90)
        self.assess(10)
        self.assertIn("b1 builder 90 1 keep", self.scores())

    def test_a_later_answer_does_not_take_a_mistake_back(self) -> None:
        self.assess(34)
        for msg in ("Yes, I am sure.", "Yes.\nDeciding check: ls → a"):
            for again in ({}, {"stop_hook_active": True}):
                self.run_guard("SubagentStop", "assessor", agent_id="j1", last_assistant_message=msg, **again)
            self.assertIn("b1 builder 66 1 replace", self.scores())

    def test_broken_lines_in_the_log_are_skipped(self) -> None:
        self.assess(34)
        with open(self.folder / "log.jsonl", "a") as log:
            for line in ("[1]", "{", '{"agent_id": ["x"], "event": "stop", "time": "2999"}',
                         '{"agent_id": "j7", "event": "stop", "time": "2999", "assessment": {"fault": "agent"}}',
                         '{"agent_id": "j8", "event": "stop", "time": "2999", "assessment": '
                         '{"fault": "agent", "assessed": "b1", "weight": "9"}}'):
                log.write(line + "\n")
        self.assertIn("b1 builder 66 1 replace", self.scores())
        self.assertEqual(self.message("b1"), "deny")
        self.assertEqual(self.message("b2"), "allow")

    def test_assessment_handed_over_in_auto_mode(self) -> None:
        def hand_over(message: str, by: str = "j1") -> dict:
            return self.run_guard("PreToolUse", "assessor", agent_id=by, tool_name="SubagentHandback",
                                  tool_input={"message": message})
        self.assertIn("Weight", json.dumps(hand_over("Result: done\nDeciding check: ls → a")))
        self.assertEqual(hand_over(self.report(40)), {})
        self.assertEqual(self.run_guard("SubagentStop", "assessor", agent_id="j1", last_assistant_message="Bye."), {})
        self.assertIn("b1 builder 60 1 replace", self.scores())
        self.assertEqual(hand_over(self.report(10), by="j2"), {})
        closing = "Handed over.\nDeciding check: ls → a"  # not the report, though it has a deciding check
        self.assertEqual(self.run_guard("SubagentStop", "assessor", agent_id="j2", last_assistant_message=closing), {})
        self.assertIn("b1 builder 50 2 replace", self.scores())

    def test_mistakes_of_an_earlier_run_do_not_count(self) -> None:
        self.assess(40)
        (self.folder / "run.json").write_text('{"started": "2999-01-01T00:00:00Z"}')
        self.assertIn("No mistakes", self.scores())
        self.assertEqual(self.message("b1"), "allow")

    def test_a_replaced_agent_shows_as_stopped(self) -> None:
        self.assess(40)
        (self.folder / "stopped.txt").write_text("b1\n")
        self.assertIn("60 1 stopped", self.scores())

    def test_the_conductor_changes_the_bar_and_the_record_only_with_an_ok(self) -> None:
        for rel in (".claude/orchestra.json", ".claude/orchestra/log.jsonl"):
            self.assertEqual(self.write(None, rel), "ask", rel)
            self.assertEqual(self.bash(None, f"echo x >> {rel}"), "ask", rel)
            self.assertEqual(self.bash(None, f"cat {rel}"), "allow", rel)
        self.assertEqual(self.write(None, ".claude/orchestra/state.md"), "allow")

    def test_the_log_table_still_works(self) -> None:
        self.assess(40)
        out = subprocess.run([sys.executable, str(GUARD), "--log-summary"], capture_output=True, text=True, check=True,
                             env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)}).stdout
        self.assertRegex(out, r"(?m)^assessor .*done:1$")


class DeployRules(GuardCase):
    DEPLOYS = (
        "kubectl apply -f k8s/", "kubectl -n prod delete pod x", "kubectl --context=prod rollout restart deploy/api",
        "helm upgrade --install api ./chart", "terraform apply -auto-approve", "terraform -chdir=infra destroy",
        "tofu apply", "pulumi up --yes", "ansible-playbook -i prod site.yml",
        "docker push x/y:1", "docker compose push", "docker buildx build --push -t x .", "docker stack deploy -c a.yml web",
        "cdk deploy", "npx cdk deploy", "sam deploy", "serverless deploy --stage prod", "eb deploy",
        "aws ecs update-service --cluster a --service b", "aws --profile prod s3 sync dist s3://site",
        "gcloud run deploy api --image x", "az webapp up", "az --verbose group delete -n x",
        "vercel", "npx vercel@latest --prod", "vercel deploy", "netlify deploy --prod", "npx wrangler deploy",
        "firebase deploy", "fly deploy", "railway up", "heroku container:release web",
        "kamal deploy", "cap production deploy", "make deploy", "make -C infra deploy-prod", "npm run deploy", "yarn deploy:prod",
        "./deploy.sh prod", "bash scripts/deploy.sh", "scp a.tar user@host:/srv", "rsync -az dist/ user@host:/srv",
        "npm publish", "cargo publish", "twine upload dist/*", "python3 -m twine upload dist/*", "gem push x.gem",
        "gh release create v1", "gh workflow run deploy.yml",
    )

    def test_specialists_do_not_deploy(self) -> None:
        for cmd in self.DEPLOYS:
            for role in ("builder", "tester", "reviewer"):
                with self.subTest(cmd=cmd, role=role):
                    self.assertEqual(self.bash(role, cmd), "deny")

    def test_deploying_through_another_command(self) -> None:
        for cmd in ("cd infra && terraform apply", "sudo kubectl apply -f x", "bash -c 'docker push x'",
                    "ssh host 'kubectl apply -f x'", "echo x | xargs kubectl delete pod", "A=1 fly deploy"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash("builder", cmd), "deny")

    def test_looking_and_building_are_no_deployment(self) -> None:
        for cmd in ("kubectl get pods", "kubectl -n prod logs api", "kubectl apply -f x --dry-run=client", "helm template ./chart",
                    "helm list", "terraform plan", "terraform validate", "terraform fmt -check", "pulumi preview",
                    "docker build -t x .", "docker ps", "docker compose up -d", "docker compose config",
                    "ansible-playbook --check site.yml", "cdk synth", "aws s3 ls", "aws sts get-caller-identity",
                    "gcloud config list", "vercel --version", "npm publish --dry-run", "cargo publish --dry-run", "npm run build",
                    "make build", "cat deploy.sh", "grep -rn deploy src", "ls deploy", "git log --grep deploy",
                    "gh release list", "gh run list", "echo terraform apply", "ssh host uptime"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash("builder", cmd), "allow")

    def test_a_disabled_dry_run_deploys(self) -> None:
        for cmd in ("kubectl apply -f x --dry-run=none", "npm publish --dry-run=false", "kubectl exec x -- run --dry-run"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash("builder", cmd), "deny")

    def test_other_agents_only_during_a_run_and_never_the_conductor(self) -> None:
        def other() -> dict:
            return self.run_guard("PreToolUse", agent_type="Explore", agent_id="x", tool_name="Bash",
                                  tool_input={"command": "terraform apply"})
        self.assertEqual(other(), {})
        self.start_run()
        self.assertEqual(other()["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.bash(None, "terraform apply"), "allow")

    def test_deploy_overrides(self) -> None:
        config = self.root / ".claude" / "orchestra.json"
        config.write_text(json.dumps({"extra_deploy_commands": [r"^\./bin/ship\b"]}))
        self.assertEqual(self.bash("builder", "./bin/ship"), "deny")
        self.assertEqual(self.bash("builder", "terraform apply"), "deny")
        config.write_text(json.dumps({"deploy_commands": []}))
        self.assertEqual(self.bash("builder", "terraform apply"), "allow")


class EverydayWrites(GuardCase):
    """Commands that write files without looking like it, and the same commands when they only read."""

    def check(self, role: str | None, want: str, *commands: str) -> None:
        for cmd in commands:
            with self.subTest(role=role, cmd=cmd):
                self.assertEqual(self.bash(role, cmd), want)

    def test_commands_behind_setsid_and_stdbuf(self) -> None:
        self.check("reviewer", "deny", "setsid git push", "setsid -w git push", "stdbuf -o0 git push", "stdbuf -o 0 -e L git push",
                   "stdbuf --output=L rm src/a.py")
        self.check("reviewer", "allow", "stdbuf -oL git log", "setsid ls")

    def test_find_delete(self) -> None:
        self.check("reviewer", "deny", "find . -name '*.py' -delete", "find src/app -delete")
        self.check("builder", "deny", "find . -name '*.py' -delete", "find -name x -delete", "find src/app src/lib -delete",
                   "find . \\( -name a -o -name b \\) -delete", "find -L src -type f -delete")
        self.check("builder", "allow", "find src/app -name '*.pyc' -delete", "find . -name '*.py'",
                   "find src/app \\( -name a -o -name b \\) -delete")

    def test_output_options(self) -> None:
        commands = ("curl -o {} http://x/y", "curl -sSLo {} http://x/y", "curl -s http://x/y --output {}", "curl --output={} http://x/y",
                    "sort -o {} a", "sort -uo {} a", "sort --output={} a", "git diff --output={}", "git diff --output {} main",
                    "git log -p --output={}")
        for cmd in commands:
            self.check("reviewer", "deny", cmd.format("src/app/a.py"))
            self.check("builder", "deny", cmd.format("src/lib/a.py"))
            self.check("builder", "allow", cmd.format("src/app/a.py"))
        self.check("builder", "deny", "curl -O http://x/a.py", "curl -sSLO $URL", "curl -O --output-dir src/lib http://x/a.py",
                   "cd src/app && curl --output-dir ../lib -o a http://x")
        self.check("builder", "allow", "cd src/app && curl -fsSLO http://x/a.py?v=1", "curl -O --output-dir src/app http://x/a.py",
                   "curl --output-dir src/app -o a.py http://x", "curl --output-dir src/lib -o /dev/null http://x")
        self.check("reviewer", "allow", "curl -s http://x/y", "curl -o /dev/null -w '%{http_code}' http://x", "curl -o - http://x",
                   "curl -H 'Accept: application/json' http://x/y", "sort a", "sort -t o a", "git diff --stat", "sort -u a | head")

    def test_extracting_archives(self) -> None:
        (self.root / "src" / "app").mkdir(parents=True)
        for cmd in ("tar xf a.tar", "tar -xzf a.tgz", "tar -zxvf a.tgz", "tar --extract -f a.tar", "tar -f a.tar -x", "unzip a.zip",
                    "unzip -oq a.zip", "curl -s http://x/a.tgz | tar xz"):
            self.check("reviewer", "deny", cmd)
            self.check("builder", "deny", cmd)
            self.check("builder", "allow", f"cd src/app && {cmd}")
        self.check("builder", "deny", "tar xf a.tar -C src/lib", "unzip a.zip -d src/lib", "tar --directory=src -xf a.tar")
        self.check("builder", "allow", "tar xf a.tar -C src/app", "tar -xzC src/app -f a.tgz", "unzip -o a.zip -d src/app/x",
                   "tar xf a.tar --directory src/app")
        self.check("reviewer", "allow", "tar tf a.tar", "tar -tzvf a.tgz", "tar xOf a.tar x", "tar -xzf a.tgz -O x", "unzip -l a.zip",
                   "unzip -p a.zip x", "unzip -t a.zip")

    def test_the_conductor_is_asked_as_for_other_writes(self) -> None:
        self.start_run()
        self.check(None, "ask", "curl -o composer.json http://x/y", "sort -o package.json a")
        self.check(None, "deny", "tar xf a.tar -C vendor/pkg", "find vendor/pkg -delete", "setsid git push")
        self.check(None, "allow", "tar xf a.tar", "curl -o a.html http://x/y", "find . -name '*.pyc' -delete")


class Containers(GuardCase):
    """A command run inside a container follows the same rules as one typed directly."""

    INTO = ("docker compose exec app", "docker exec app", "docker-compose exec app", "docker compose run app",
            "docker-compose run --rm app", "docker run php:8.3", "docker container exec app", "podman exec app",
            "podman compose exec app")

    def check(self, role: str | None, want: str, *commands: str) -> None:
        for cmd in commands:
            with self.subTest(role=role, cmd=cmd):
                self.assertEqual(self.bash(role, cmd), want)

    def test_every_way_into_a_container(self) -> None:
        self.start_run()
        for into in self.INTO:
            self.check(None, "ask", f"{into} composer require a/b")
            self.check("builder", "deny", f"{into} composer require a/b")

    def test_the_conductor_is_asked(self) -> None:
        self.start_run()
        for into in self.INTO[:2]:
            self.check(None, "ask", f"{into} composer update", f"{into} npm install x", f"{into} git commit -m x",
                       f"{into} php artisan migrate")
            self.check(None, "deny", f"{into} git push")

    def test_a_builder_runs_no_tests_and_changes_no_dependencies(self) -> None:
        for into in self.INTO[:2]:
            self.check("builder", "deny", f"{into} php artisan test", f"{into} vendor/bin/phpunit", f"{into} npm install x",
                       f"{into} php vendor/bin/phpunit", f"{into} git commit -m x", f"{into} php artisan migrate")
        self.check("builder", "deny", "docker compose exec db mysql -e 'x' && docker compose exec app git push")
        self.check("data-finder", "deny", 'docker compose exec db mysql -e "DELETE FROM t"')
        self.check("data-finder", "allow", 'docker compose exec db mysql -e "SELECT 1"')

    def test_tests_started_with_php(self) -> None:
        self.check("builder", "deny", "php vendor/bin/phpunit", "php vendor/bin/pest", "php bin/phpunit",
                   "php -d memory_limit=-1 vendor/bin/phpunit --filter x", "php -dmemory_limit=-1 vendor/bin/pest",
                   "php -d memory_limit=-1 artisan test", "php8.3 vendor/bin/phpunit")
        self.check("builder", "allow", "php -v", "php artisan route:list", "php tools/pest/convert.php")

    def test_options_before_the_container(self) -> None:
        for cmd in ("docker compose exec -u www app", "docker compose exec -T app", "docker compose exec -e A=b -w /app app",
                    "docker compose -f file.yml -p name --env-file x exec app", "docker compose --profile dev exec --index 2 app",
                    "docker exec -it app", "docker exec -itu www app", "docker exec -uwww app", "docker exec --user=www app",
                    "docker --context x exec --env-file x app", "docker-compose -f a.yml -f b.yml exec -T app",
                    "docker run --rm -it -v .:/app -w /app --network host php:8.3", "sudo docker exec app",
                    "docker compose run --rm --no-deps -e A=b app", "A=1 docker compose exec app",
                    "docker compose exec app env A=1"):
            self.check("builder", "deny", f"{cmd} composer require a/b", f"{cmd} vendor/bin/phpunit")

    def test_scripts_for_a_shell_in_the_container(self) -> None:
        self.check("builder", "deny", "docker compose exec app sh -c 'cd /app && composer require a/b'",
                   "docker exec -it app bash -lc 'vendor/bin/phpunit'", "docker exec -i app sh <<< 'git push'",
                   "echo 'git push' | docker exec -i app sh", "docker exec -i app bash <<EOF\ngit push\nEOF",
                   "bash -c 'docker compose exec app git push'", "echo a/b | xargs docker exec app composer require",
                   "ssh host 'docker exec app composer update'")
        self.start_run()
        self.check(None, "ask", "docker compose exec app sh -c 'cd /app && composer require a/b'",
                   "docker compose exec app bash -c 'git commit -m x'")

    def test_an_image_or_service_that_is_the_tool(self) -> None:
        self.check("builder", "deny", "docker run --rm -v .:/app composer require a/b", "docker compose run --rm composer update",
                   "docker run composer:2 composer require a/b", "docker run alpine/git push", "docker compose run phpunit",
                   "docker run --entrypoint composer php:8.3 require a/b", "docker run --entrypoint=sh x -c 'git push'")
        self.start_run()
        self.check(None, "ask", "docker run composer require a/b", "docker run composer composer require a/b")

    def test_another_command_for_such_an_image_or_service(self) -> None:
        self.check("builder", "deny", "docker run --rm -v .:/app composer sh -c 'composer require a/b'",
                   "docker run --rm composer:2 php vendor/bin/phpunit", "docker compose run --rm npm yarn add x",
                   "docker compose run --rm npm sh -c 'npm install x'", "echo 'git push' | docker run -i composer sh")
        self.start_run()
        self.check(None, "ask", "docker compose run --rm composer sh -c 'composer require a/b'",
                   "docker compose run --rm npm install x")

    def test_scripts_from_a_heredoc_or_a_pipe_write_in_the_container(self) -> None:
        self.check("builder", "deny", "echo 'echo x > src/app/a' | docker exec -i app sh",
                   "docker exec -i app sh <<'EOF'\necho x > src/app/a\nEOF")
        self.start_run()
        self.check(None, "ask", "docker compose exec -T app bash <<'EOF'\nrm /app/composer.json\nEOF",
                   "echo 'rm /app/composer.json' | docker exec -i app sh")
        self.check(None, "allow", "echo 'rm /app/composer.json' > notes.txt; docker exec app ls")

    def test_options_without_a_value(self) -> None:
        self.check("builder", "deny", "podman exec -l composer require a/b", "podman exec --latest -it composer require a/b",
                   "docker-compose --no-ansi exec app composer require a/b")

    def test_artisan_by_its_path(self) -> None:
        self.check("builder", "deny", "php ./artisan test", "docker exec app php /var/www/html/artisan test")

    def test_many_options_are_checked_quickly(self) -> None:
        start = time.time()
        self.check("builder", "allow", "php " + "-d " * 60 + "x")
        self.assertLess(time.time() - start, 5)

    def test_harmless_commands(self) -> None:
        self.start_run()
        for role in (None, "builder", "reviewer"):
            self.check(role, "allow", "docker compose exec app php -v", "docker compose exec app ls", "docker compose up -d",
                       "docker ps", "docker compose exec app", "docker compose exec app git status", "docker run --rm alpine",
                       "docker compose exec app sh", "docker compose exec app npm ci", "docker logs app",
                       "docker compose exec app cat composer.json 2>/dev/null", "docker compose exec app echo git push")

    def test_the_tester_runs_tests_one_at_a_time(self) -> None:
        self.check("tester", "allow", "docker compose exec app php artisan test")
        self.start_run()
        self.check(None, "deny", "vendor/bin/phpunit", "docker exec app vendor/bin/phpunit")

    def test_specialists_write_nothing_in_a_container(self) -> None:
        self.check("builder", "deny", "docker compose exec app rm src/app/x.py", "docker compose exec app sh -c 'echo x > /tmp/a'",
                   "docker compose exec app sed -i s/a/b/ /app/src/app/x.py", "docker compose exec app mkdir src/app/new")
        self.check("reviewer", "deny", "docker compose exec app touch x")
        # the shell outside the container writes this one
        self.check("builder", "allow", "docker compose exec app php -v > src/app/version.txt")

    def test_a_cd_in_a_container_does_not_move_the_project(self) -> None:
        self.check("test-author", "allow", "docker exec app sh -c 'cd /app && ls'; bash -c 'echo x > tests/a.txt'")

    def test_the_conductors_writes_in_a_container(self) -> None:
        self.start_run()
        self.check(None, "ask", "docker compose exec app sed -i s/a/b/ /var/www/html/composer.json",
                   "docker compose exec app rm package.json", "docker compose exec app cp /tmp/composer.json /app",
                   "docker compose exec app rm /app/database/migrations/x.php",
                   "docker compose exec app sh -c 'cd /app/database/migrations && rm x.php'")
        self.check(None, "deny", "docker compose exec app rm /app/vendor/pkg/a.php",
                   "docker compose exec app sh -c 'composer require a/b; echo x > .claude/x'")
        self.check(None, "allow", "docker compose exec app rm /tmp/x", "docker compose exec app chmod -R 775 storage",
                   "docker compose exec app mkdir -p database/migrations")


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


    def test_dependency_overrides(self) -> None:
        (self.root / ".claude" / "orchestra.json").write_text(json.dumps({
            "approval_paths": ["composer.json"], "composer_commands": [r"^composer\s+require\b"],
            "dependency_commands": [r"^npm\s+install\b"], "extra_dependency_commands": [r"^go\s+get\b"],
        }))
        self.start_run()
        self.assertEqual(self.write(None, "composer.json"), "ask")
        self.assertEqual(self.write(None, "package.json"), "allow")
        self.assertEqual(self.bash(None, "composer require a/b"), "ask")
        self.assertEqual(self.bash(None, "composer update"), "allow")
        self.assertEqual(self.bash(None, "npm install x"), "ask")
        self.assertEqual(self.bash(None, "go get x"), "ask")
        self.assertEqual(self.bash(None, "pip install x"), "allow")


class StoppedAgents(GuardCase):
    """F24: an agent the conductor stopped with TaskStop is gone for good."""

    write_as = WriteScope.write_as
    REPORT = "Result: done\nDeciding check: ls → x"

    def setUp(self) -> None:
        super().setUp()
        self.start_run()

    def task_stop(self, agent_id: str, task_type: str = "local_agent") -> None:
        self.run_guard("PostToolUse", tool_name="TaskStop", tool_input={"task_id": agent_id},
                       tool_response={"message": "Successfully stopped", "task_id": agent_id, "task_type": task_type})

    def message(self, to: str, **ti: object) -> str:
        return self.decision(None, "SendMessage", to=to, message="go on", **ti)

    def test_new_builder_takes_over_at_once(self) -> None:
        self.assertEqual(self.write_as("b1", "src/app/x.py"), "allow")
        self.assertEqual(self.write_as("b2", "src/app/x.py"), "deny")
        self.task_stop("b1")
        self.assertEqual(self.write_as("b2", "src/app/x.py"), "allow")

    def test_stopped_agent_can_do_nothing(self) -> None:
        self.assertEqual(self.write_as("b1", "src/app/x.py"), "allow")
        self.task_stop("b1")
        self.assertEqual(self.write_as("b1", "src/app/x.py"), "deny")  # nobody took its files yet
        for role, tool, ti in (("builder", "Bash", {"command": "ls"}),
                               ("builder", "SendMessage", {"to": "main", "message": "x"}),
                               ("builder", "SubagentHandback", {"message": self.REPORT})):
            out = self.run_guard("PreToolUse", role, agent_id="b1", tool_name=tool, tool_input=ti)
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny", tool)
        out = self.run_guard("PreToolUse", agent_type="Explore", agent_id="b1", tool_name="Bash",
                             tool_input={"command": "ls"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_stopped_agent_gets_no_messages(self) -> None:
        self.assertEqual(self.message("b1"), "allow")
        self.task_stop("b1")
        self.assertEqual(self.message("b1"), "deny")
        self.assertEqual(self.message("builder", recipient="b1"), "deny")  # a name for the same agent
        self.assertEqual(self.message("b2"), "allow")
        self.assertEqual(self.message("b11"), "allow")

    def test_conductor_can_list_an_agent_that_already_finished(self) -> None:
        """Claude Code refuses TaskStop for it, and runs no hook."""
        listing = "echo b1 >> .claude/orchestra/stopped.txt"
        self.assertEqual(self.bash("builder", listing), "deny")
        self.assertEqual(self.bash(None, listing), "allow")
        (self.root / ".claude" / "orchestra" / "stopped.txt").write_text("b1\n")
        self.assertEqual(self.message("b1"), "deny")
        self.assertEqual(self.write_as("b1", "src/app/x.py"), "deny")

    def test_stopped_agent_that_wakes_up_is_told_to_end(self) -> None:
        self.assertEqual(self.run_guard("SubagentStart", "builder", agent_id="b1"), {})
        self.task_stop("b1")
        out = self.run_guard("SubagentStart", "builder", agent_id="b1")["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "SubagentStart")
        self.assertIn("stopped for good", out["additionalContext"])
        self.assertEqual(self.run_guard("SubagentStop", "builder", agent_id="b1", last_assistant_message="ok"), {})
        self.assertEqual(self.run_guard("SubagentStart", "builder", agent_id="b2"), {})

    def test_stopped_tester_frees_the_test_lock(self) -> None:
        def pytest(agent: str) -> dict:
            return self.run_guard("PreToolUse", "tester", agent_id=agent, tool_name="Bash",
                                  tool_input={"command": "pytest -q"})
        self.assertEqual(pytest("t1"), {})
        self.assertNotEqual(pytest("t2"), {})
        self.task_stop("t1")
        self.assertEqual(pytest("t2"), {})

    def test_only_agents_stopped_during_a_run(self) -> None:
        self.task_stop("sh1", task_type="local_bash")
        self.assertEqual(self.message("sh1"), "allow")
        (self.root / ".claude" / "orchestra" / "run.json").unlink()
        self.task_stop("b1")
        self.assertEqual(self.write_as("b1", "src/app/x.py"), "allow")
        self.assertFalse((self.root / ".claude" / "orchestra" / "stopped.txt").exists())

    def test_hooks_receive_the_calls(self) -> None:
        hooks = json.loads((GUARD.parent / "hooks.json").read_text())["hooks"]
        for event, tool in (("PreToolUse", "SendMessage"), ("PostToolUse", "TaskStop")):
            self.assertTrue(any(tool in h["matcher"].split("|") for h in hooks[event]), tool)


class DecidingCheck(GuardCase):
    def stop(self, msg: str, active: bool = False) -> dict:
        return self.run_guard("SubagentStop", "builder", last_assistant_message=msg,
                              stop_hook_active=active)

    def test_report_needs_deciding_check(self) -> None:
        self.assertEqual(self.stop("Result: done\nDeciding check: pytest -q tests/x.py → 1 passed"), {})
        self.assertEqual(self.stop("Result: done\n**Deciding check:** git diff --stat → 2 files"), {})
        self.assertEqual(self.stop("Result: done")["decision"], "block")
        self.assertEqual(self.stop("Result: done", active=True), {})


class Setups(GuardCase):
    """The score of each role, model and effort over its last 20 runs, and the setup to use."""

    def setUp(self) -> None:
        super().setUp()
        self.lines: list[dict] = []

    def add(self, runs: int, weight: int = 0, role: str = "builder", model: str = "claude-sonnet-5-6",
            effort: str | None = "low") -> None:
        """One agent in each of these new runs; with a weight, each makes one mistake."""
        for _ in range(runs):
            n = len(self.lines)
            self.lines += [{"event": "start", "agent_id": f"a{n}", "role": role, "run": f"r{n}"},
                           {"event": "stop", "agent_id": f"a{n}", "role": role, "model": model, "effort": effort}]
            if weight:
                self.lines.append({"event": "stop", "agent_id": f"j{n}", "role": "assessor",
                                   "assessment": {"assessed": f"a{n}", "fault": "agent", "weight": weight}})

    def setups(self) -> str:
        path = self.root / ".claude" / "orchestra" / "log.jsonl"
        path.write_text("".join(json.dumps(e) + "\n" for e in self.lines))
        out = subprocess.run([sys.executable, str(GUARD), "--setups"], capture_output=True, text=True, check=True,
                             env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)})
        return "\n".join(" ".join(line.split()) for line in out.stdout.splitlines())

    def test_no_log(self) -> None:
        self.assertIn("No setup", self.setups())

    def test_a_good_setup_is_kept(self) -> None:
        self.add(9)
        self.add(1, weight=50)
        self.assertIn("builder sonnet low 10 10 95.0 keep", self.setups())

    def test_under_the_bar_after_ten_runs_the_next_setup_is_used(self) -> None:
        self.add(9, weight=30)
        self.assertIn("builder sonnet low 9 9 70.0 keep", self.setups())
        self.add(1, weight=30)
        self.assertIn("builder sonnet low 10 10 70.0 use sonnet medium", self.setups())

    def test_at_the_bar_is_not_under_it_and_the_project_sets_the_bar(self) -> None:
        self.add(10, weight=25)
        self.assertIn("75.0 keep", self.setups())
        (self.root / ".claude" / "orchestra.json").write_text('{"score_bar": 80}')
        self.assertIn("75.0 use sonnet medium", self.setups())

    def test_just_under_the_bar_is_under_it(self) -> None:
        self.add(24, weight=25)
        self.add(1, weight=26)
        for n, e in enumerate(e for e in self.lines if e["event"] == "start"):
            e["run"] = f"r{n % 10}"
        self.assertIn("builder sonnet low 10 25 75.0 use sonnet medium", self.setups())

    def test_a_setup_that_is_under_the_bar_too_is_skipped(self) -> None:
        self.add(10, weight=30)
        self.add(10, weight=30, effort="medium")
        self.assertIn("builder sonnet low 10 10 70.0 use opus medium", self.setups())

    def test_the_strongest_setup_needs_better_instructions(self) -> None:
        for model, effort in (("claude-opus-5-6", "medium"), ("claude-opus-5-6", "high")):
            self.add(10, weight=30, model=model, effort=effort)
        self.assertIn("builder opus medium 10 10 70.0 use opus high, instructions need work", self.setups())
        self.assertIn("builder opus high 10 10 70.0 instructions need work", self.setups())

    def test_only_the_last_20_runs_of_the_setup_count(self) -> None:
        self.add(10, weight=90)
        self.add(20)
        self.assertIn("builder sonnet low 20 20 100.0 keep", self.setups())
        self.lines.clear()
        self.add(10, weight=90)
        self.add(20, effort="medium")  # runs of another setup don't push these out
        self.assertIn("builder sonnet low 10 10 10.0 use sonnet medium", self.setups())

    def test_agents_of_one_run_count_as_one_run(self) -> None:
        self.add(12, weight=30)
        for e in self.lines:
            if e["event"] == "start":
                e["run"] = "r"
        self.assertIn("builder sonnet low 1 12 70.0 keep", self.setups())

    def test_roles_are_scored_apart(self) -> None:
        self.add(10, weight=30)
        self.add(10, role="scout")
        self.assertIn("scout sonnet low 10 10 100.0 keep", self.setups())

    def test_a_setup_outside_the_table_gets_no_advice(self) -> None:
        self.add(10, weight=30, model="model-x", effort=None)
        self.assertIn("builder model-x ? 10 10 70.0 not in the table", self.setups())

    def test_agents_without_a_run_or_a_stop_do_not_count(self) -> None:
        self.add(2)
        del self.lines[0]["run"]  # from a version that didn't log it
        del self.lines[3]
        self.assertIn("No setup", self.setups())

    def test_the_log_ties_an_agent_to_its_run(self) -> None:
        started = "2026-01-01T10:00:00Z"
        (self.root / ".claude" / "orchestra" / "run.json").write_text(json.dumps({"started": started}))
        self.run_guard("SubagentStart", "builder", agent_id="b1")
        [event] = [json.loads(x) for x in (self.root / ".claude/orchestra/log.jsonl").read_text().splitlines()]
        self.assertEqual(event["run"], started)


class SpawnLog(GuardCase):
    """F11: .claude/orchestra/log.jsonl records every agent of a run."""

    REPORT = "Result: done\nDeciding check: pytest -q → 1 passed"

    def setUp(self) -> None:
        super().setUp()
        self.log = self.root / ".claude" / "orchestra" / "log.jsonl"
        (self.root / ".claude" / "orchestra" / "run.json").write_text(
            '{"workflow":"deliver","ticket":"1001","mode":"team","started":"x"}')

    def events(self) -> list[dict]:
        return [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []

    def begin(self, role: str = "builder", agent: str = "a1") -> None:
        self.assertEqual(self.run_guard("SubagentStart", role, agent_id=agent), {})

    def stop(self, msg: str | None = None, agent: str = "a1", role: str = "builder", **extra: object) -> dict:
        return self.run_guard("SubagentStop", role, agent_id=agent,
                              last_assistant_message=self.REPORT if msg is None else msg, **extra)

    def transcript(self, *messages: tuple[str, str, int, int], name: str = "t.jsonl") -> str:
        """Each message is (id, model, input tokens, output tokens)."""
        lines = [json.dumps({"type": "user", "message": {"content": "SECRET PROMPT"}}), "not json"]
        lines += [json.dumps({"type": "assistant", "message": {
            "id": i, "model": m, "usage": {"input_tokens": a, "output_tokens": b,
                                           "cache_read_input_tokens": 100, "cache_creation_input_tokens": 5}}})
            for i, m, a, b in messages]
        path = self.root / name
        path.write_text("\n".join(lines) + "\n")
        return str(path)

    def summary(self) -> str:
        return subprocess.run([sys.executable, str(GUARD), "--log-summary"], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              cwd=self.root, check=True,
                              env={k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}).stdout

    def test_start_event(self) -> None:
        self.begin()
        [e] = self.events()
        self.assertEqual({k: e[k] for k in ("event", "agent_id", "role", "ticket", "workflow", "mode")},
                         {"event": "start", "agent_id": "a1", "role": "builder", "ticket": "1001",
                          "workflow": "deliver", "mode": "team"})
        self.assertRegex(e["time"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_other_agents_are_logged_by_type(self) -> None:
        self.run_guard("SubagentStart", agent_type="Explore", agent_id="x1")
        self.run_guard("SubagentStop", agent_type="Explore", agent_id="x1",
                       last_assistant_message="hi\nDeciding check: ls → a")
        self.assertEqual([(e["event"], e["role"]) for e in self.events()],
                         [("start", "other:Explore"), ("stop", "other:Explore")])

    def test_only_agent_denials_are_logged_without_content(self) -> None:
        self.assertEqual(self.write("scout", "secret-client.md"), "deny")
        self.assertEqual(self.bash("builder", "git push origin secret-client"), "deny")
        self.assertEqual(self.bash("scout", "ls"), "allow")
        self.assertEqual(self.bash(None, "git push"), "deny")
        self.assertEqual([(e["event"], e["role"], e["tool"]) for e in self.events()],
                         [("deny", "scout", "Write"), ("deny", "builder", "Bash")])
        self.assertNotIn("secret-client", self.log.read_text())

    def test_stop_event_sums_the_transcript(self) -> None:
        path = self.transcript(("m1", "model-a", 10, 1), ("m1", "model-a", 10, 7), ("m2", "model-a", 20, 3),
                               ("m3", "<synthetic>", 0, 0))
        self.assertEqual(self.stop(agent_transcript_path=path), {})
        [e] = self.events()
        self.assertEqual(e["model"], "model-a")
        self.assertEqual(e["tokens"], {"input": 30, "output": 10, "cache_read": 200, "cache_write": 10})
        self.assertEqual((e["result"], e["deciding_check"]), ("done", True))
        self.assertNotIn("SECRET", self.log.read_text())

    def test_report_sent_back_is_not_a_stop(self) -> None:
        self.assertEqual(self.stop("Result: done")["decision"], "block")
        self.assertEqual(self.events(), [])
        self.assertEqual(self.stop("**Result:** needs decision", stop_hook_active=True), {})
        [e] = self.events()
        self.assertEqual((e["result"], e["deciding_check"]), ("needs decision", False))

    def test_unknown_result_text_is_not_copied(self) -> None:
        self.stop("Result: ACME Ltd owes 5\nDeciding check: ls → x")
        self.assertIsNone(self.events()[0]["result"])
        self.assertNotIn("ACME", self.log.read_text())

    def test_bad_transcripts_do_not_stop_the_agent(self) -> None:
        odd = self.root / "odd.jsonl"
        odd.write_text('[1]\n{"type":"assistant","message":"x"}\n'
                       '{"type":"assistant","message":{"id":"m","model":"m","usage":{"input_tokens":"x"}}}\n')
        for path in (None, 7, str(self.root / "missing.jsonl"), str(self.root), str(odd)):
            extra = {} if path is None else {"agent_transcript_path": path}
            self.assertEqual(self.stop(**extra), {}, path)
        self.assertEqual(len(self.events()), 5)
        for e in self.events()[:4]:
            self.assertIsNone(e["model"])
            self.assertIsNone(e["tokens"])

    def test_unwritable_log_changes_no_decision(self) -> None:
        self.log.mkdir()
        self.begin()
        self.assertEqual(self.write("scout", "x.md"), "deny")
        self.assertEqual(self.bash("scout", "ls"), "allow")
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.stop("Result: done")["decision"], "block")

    def test_broken_run_file_still_logs(self) -> None:
        for text in ("", "[]", "{bad"):
            (self.root / ".claude" / "orchestra" / "run.json").write_text(text)
            self.begin()
        self.assertEqual([e["ticket"] for e in self.events()], [None] * 3)

    def test_nothing_without_a_run(self) -> None:
        (self.root / ".claude" / "orchestra" / "run.json").unlink()
        self.begin()
        self.assertEqual(self.write("scout", "x.md"), "deny")
        self.stop()
        self.assertFalse(self.log.exists())

    def test_agents_stopping_together_write_whole_lines(self) -> None:
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR", "ORCHESTRA_ROLE")}
        procs = [subprocess.Popen([sys.executable, str(GUARD)], stdin=subprocess.PIPE, text=True, env=env)
                 for _ in range(12)]
        for i, p in enumerate(procs):
            assert p.stdin
            p.stdin.write(json.dumps({"hook_event_name": "SubagentStop", "cwd": str(self.root),
                                      "agent_type": "orchestra:scout", "agent_id": f"a{i}",
                                      "last_assistant_message": self.REPORT}))
            p.stdin.close()
        for p in procs:
            self.assertEqual(p.wait(), 0)
        self.assertEqual({e["agent_id"] for e in self.events()}, {f"a{i}" for i in range(12)})

    def test_summary(self) -> None:
        self.begin(agent="a1")
        self.write("scout", "x.md")  # agent a-scout: denied once, never stopped
        self.stop(agent_transcript_path=self.transcript(("m1", "model-a", 10, 1)))
        # Sent back to fix findings: the same agent and transcript, now longer.
        self.begin(agent="a1")
        self.stop(agent_transcript_path=self.transcript(("m1", "model-a", 10, 1), ("m2", "model-a", 20, 2)))
        self.begin(agent="a2")  # killed
        with open(self.log, "a") as fh:
            fh.write('{"half a line\n[]\n')
        rows = [line.split() for line in self.summary().splitlines()]
        self.assertEqual(rows[0], ["role", "model", "agents", "input", "output", "cache_read", "cache_write",
                                   "denials", "results"])
        self.assertIn(["builder", "model-a", "1", "30", "3", "200", "10", "0", "done:1"], rows)
        self.assertIn(["builder", "?", "1", "0", "0", "0", "0", "0", "no", "stop:1"], rows)
        self.assertIn(["scout", "?", "1", "0", "0", "0", "0", "1", "no", "stop:1"], rows)

    def test_restarted_then_killed_is_no_stop(self) -> None:
        self.begin()
        self.stop()
        self.begin()
        self.assertIn("no stop:1", self.summary())
        self.assertNotIn("done:1", self.summary())

    def test_effort_is_logged_and_groups_the_summary(self) -> None:
        path = self.transcript(("m1", "model-a", 10, 1))
        for agent, level in (("a1", "high"), ("a2", "high"), ("a3", "low"), ("a4", None)):
            extra = {"effort": {"level": level}} if level else {}
            self.assertEqual(self.stop(agent=agent, agent_transcript_path=path, **extra), {})
        self.assertEqual([e["effort"] for e in self.events()], ["high", "high", "low", None])
        summary = self.summary()
        self.assertRegex(summary, r"(?m)^builder +model-a \(high\) +2 ")
        self.assertRegex(summary, r"(?m)^builder +model-a \(low\) +1 ")
        self.assertRegex(summary, r"(?m)^builder +model-a +1 ")

    def test_model_from_the_hook_without_a_transcript(self) -> None:
        self.stop(model="model-b", effort={"level": "medium"})
        self.assertEqual((self.events()[-1]["model"], self.events()[-1]["tokens"]), ("model-b", None))
        self.stop(model="model-b", agent_transcript_path=self.transcript(("m1", "model-a", 10, 1)))
        self.assertEqual(self.events()[-1]["model"], "model-a")

    def test_odd_effort_and_model_are_left_empty(self) -> None:
        for effort, model in (("high", 7), ({"level": 3}, {}), ([], None), ({}, "")):
            self.assertEqual(self.stop(effort=effort, model=model), {})
            self.assertEqual((self.events()[-1]["effort"], self.events()[-1]["model"]), (None, None))

    def test_summary_without_a_log(self) -> None:
        self.assertIn("No spawn log", self.summary())

    # In auto mode a report arrives in a SubagentHandback call, not in the closing text.

    def hand_over(self, message: object, role: str = "builder", agent: str = "a1", **extra: object) -> str:
        out = self.run_guard("PreToolUse", role, agent_id=agent, tool_name="SubagentHandback",
                             tool_input={"message": message}, **extra)
        return out.get("hookSpecificOutput", {}).get("permissionDecision", "allow")

    def test_report_with_check_is_accepted_and_logged(self) -> None:
        self.assertEqual(self.hand_over("Result: blocked\nDeciding check: ls → x"), "allow")
        self.assertEqual(self.stop("Report delivered."), {})
        [e] = self.events()
        self.assertEqual((e["event"], e["result"], e["deciding_check"]), ("stop", "blocked", True))

    def test_report_without_check_is_sent_back_once(self) -> None:
        self.assertEqual(self.hand_over("Result: done"), "deny")
        self.assertEqual(self.hand_over("Result: done"), "allow")
        self.assertEqual(self.stop("Report delivered."), {})
        self.assertEqual([(e["event"], e["deciding_check"]) for e in self.events()], [("stop", False)])

    def test_corrected_report_counts(self) -> None:
        self.assertEqual(self.hand_over("Result: done"), "deny")
        self.assertEqual(self.hand_over(self.REPORT), "allow")
        self.stop("Report delivered.")
        self.assertTrue(self.events()[-1]["deciding_check"])

    def test_corrected_report_as_text_counts(self) -> None:
        self.hand_over("Result: blocked")
        self.assertEqual(self.stop(self.REPORT), {})
        self.assertEqual((self.events()[-1]["result"], self.events()[-1]["deciding_check"]), ("done", True))

    def test_agents_and_later_reports_are_separate(self) -> None:
        self.assertEqual(self.hand_over(self.REPORT, agent="a1"), "allow")
        self.assertEqual(self.stop("Bye.", agent="a2")["decision"], "block")
        self.assertEqual(self.stop("Bye.", agent="a1"), {})
        self.assertEqual(self.hand_over("Result: done", agent="a1"), "deny")  # resumed: a new report

    def test_nothing_of_the_report_is_kept(self) -> None:
        self.hand_over("ACME Ltd owes 5\n" + self.REPORT)
        folder = self.root / ".claude" / "orchestra"
        self.assertNotIn("ACME", "".join(p.read_text() for p in folder.iterdir()))
        self.stop("Bye.")
        self.assertEqual({p.name for p in folder.iterdir()}, {"run.json", "log.jsonl"})

    def test_other_agents_need_a_check_too(self) -> None:
        report = {"agent_type": "Explore", "agent_id": "x1", "tool_name": "SubagentHandback",
                  "tool_input": {"message": "Result: done"}}
        self.assertEqual(self.run_guard("PreToolUse", **report)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.run_guard("PreToolUse", **report), {})  # sent back once
        self.run_guard("SubagentStop", agent_type="Explore", agent_id="x1", last_assistant_message="Bye.")
        self.assertEqual(self.events()[-1]["result"], "done")

    def test_a_report_is_never_lost_to_a_guard_problem(self) -> None:
        self.assertEqual(self.hand_over(None), "deny")
        self.assertEqual(self.hand_over(None), "allow")
        shutil.rmtree(self.root / ".claude" / "orchestra")
        (self.root / ".claude" / "orchestra").write_text("not a folder")
        self.assertEqual(self.hand_over("Result: done"), "allow")

    def test_hook_receives_the_call(self) -> None:
        hooks = json.loads((GUARD.parent / "hooks.json").read_text())["hooks"]["PreToolUse"]
        self.assertTrue(any("SubagentHandback" in h["matcher"].split("|") for h in hooks))


if __name__ == "__main__":
    unittest.main()
