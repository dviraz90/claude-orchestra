"""Tests for hooks/full_tests.py and for the question at `git commit`. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "hooks"
RECORD, DIFF = ".claude/orchestra/tests.json", ".claude/orchestra/review.diff"
GREEN, NOT_RUN = "Tests: green on exactly this code", "Tests: not run on this code"
ENV = {**{k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR",)},
       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


class FullTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "project"
        self.put(".gitignore", "cache/\n")
        self.put("app.py", "x = 1\n")
        self.put(".claude/plans/feature_1.md", "plan\n")
        self.git("init", "-q")
        self.put(".git/info/exclude", ".claude/orchestra/\n")
        self.command("true")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "first")

    def put(self, path: str, text: str) -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text)

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.root, env=ENV, check=True, capture_output=True, text=True).stdout

    def command(self, command: str) -> None:
        self.put(".claude/orchestra.json", json.dumps({"full_test_command": command}))

    def run_tests(self, folder: str = ".") -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(HOOKS / "full_tests.py")], cwd=self.root / folder, env=ENV,
                              capture_output=True, text=True)

    def guard(self, tool: str, agent: str | None = None, **tool_input: str) -> tuple[str, str]:
        data = {"hook_event_name": "PreToolUse", "cwd": str(self.root), "session_id": "s", "tool_name": tool,
                "tool_input": tool_input, **({"agent_type": f"orchestra:{agent}", "agent_id": "a"} if agent else {})}
        out = subprocess.run([sys.executable, str(HOOKS / "orchestra_guard.py")], input=json.dumps(data), env=ENV,
                             capture_output=True, text=True, check=True).stdout
        answer = json.loads(out)["hookSpecificOutput"] if out.strip() else {}
        return answer.get("permissionDecision", "allow"), answer.get("permissionDecisionReason", "")

    def question(self, command: str = "git commit -m x") -> str:
        decision, reason = self.guard("Bash", command=command)
        self.assertEqual(decision, "ask", reason)
        return reason

    # the script

    def test_the_record(self) -> None:
        self.command("echo one; echo '5 passed'")
        out = self.run_tests()
        self.assertEqual(out.returncode, 0)
        self.assertIn(GREEN, out.stdout)
        record = json.loads((self.root / RECORD).read_text())
        self.assertEqual((record["command"], record["exit_code"], record["tail"]), ("echo one; echo '5 passed'", 0, ["one", "5 passed"]))
        self.assertTrue(record["tree"] and record["at"])

    def test_the_record_says_if_its_result_counts(self) -> None:
        for command, counts in (("true", True), ("false", True), ("date +%N >> made.txt", False), ("date +%N >> cache/ignored", True)):
            self.put("cache/ignored", "")
            self.command(command)
            out = self.run_tests().stdout
            self.assertIs(json.loads((self.root / RECORD).read_text())["counts"], counts, command)
            self.assertEqual("this result doesn't count" in out, not counts, command)

    def test_only_the_end_of_a_long_output_is_shown(self) -> None:
        self.command("seq 1 500")
        self.assertNotIn("\n400\n", self.run_tests().stdout)
        self.assertIn("\n400\n", (self.root / ".claude/orchestra/tests.log").read_text())

    def test_how_many_failed(self) -> None:
        for summary, failed in (("==== 2 failed, 5 passed in 0.1s ====", "2 failed"), ("FAILED (failures=1, errors=2)", "3 failed"),
                                ("Tests: 9, Assertions: 12, Errors: 1, Failures: 3.", "4 failed"),
                                ("Tests:       2 failed, 4 passed, 6 total\nSnapshots:   1 failed, 1 total", "2 failed"), ("broken", "exit code 3")):
            self.command(f"echo '{summary}'; exit 3")
            out = self.run_tests()
            self.assertEqual(out.returncode, 3)
            self.assertIn(f"Tests: RED, {failed}", out.stdout)

    def test_a_pipe_does_not_hide_a_failure(self) -> None:
        self.command("false | tail -n 1")
        self.assertIn("Tests: RED", self.run_tests().stdout)

    def test_without_a_command_nothing_is_recorded(self) -> None:
        (self.root / ".claude/orchestra.json").unlink()
        out = self.run_tests()
        self.assertEqual(out.returncode, 2)
        self.assertIn("full_test_command", out.stdout)
        self.assertFalse((self.root / RECORD).exists())

    def test_it_runs_from_a_folder_in_the_project(self) -> None:
        self.put("src/a.py", "")
        self.assertEqual(self.run_tests("src").returncode, 0)
        self.assertTrue((self.root / RECORD).exists())

    def test_a_run_that_is_cut_off_leaves_no_record(self) -> None:
        self.run_tests()
        self.command("kill -9 $PPID")
        self.run_tests()
        self.assertFalse((self.root / RECORD).exists())

    def test_nothing_is_staged(self) -> None:
        self.put("new.py", "")
        self.run_tests()
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_it_keeps_its_folder_out_of_commits(self) -> None:
        for folder in ("", "apps/shop/"):  # the project may be a folder in its repository
            self.put(".git/info/exclude", "# mine")
            self.put(f"{folder}.claude/orchestra.json", '{"full_test_command": "true"}')
            for _ in range(2):
                self.run_tests(folder or ".")
                self.assertTrue((self.root / folder / RECORD).exists())
                self.assertNotIn(".claude/orchestra/", self.git("status", "--porcelain", "-uall"))
            self.assertEqual(len((self.root / ".git/info/exclude").read_text().splitlines()), 2)

    def test_a_project_that_ignores_only_some_of_its_files(self) -> None:
        self.put(".git/info/exclude", "*.json\n")
        self.run_tests()
        self.assertNotIn(".claude/orchestra/", self.git("status", "--porcelain", "-uall"))

    # the diff for the reviewer

    def diff(self, folder: str = ".") -> str:
        self.run_tests(folder)
        return (self.root / folder / DIFF).read_text()

    def commit(self, path: str, text: str) -> None:
        self.put(path, text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", path)

    def test_the_diff_has_all_that_was_tested(self) -> None:
        self.git("switch", "-q", "-c", "feature")
        self.commit("committed.py", "a = 1\n")
        self.put("app.py", "x = 2\n")
        self.put("staged.py", "b = 1\n")
        self.git("add", "staged.py")
        self.put("new.py", "c = 1\n")
        self.put("cache/ignored.py", "d = 1\n")
        self.git("config", "color.ui", "always")
        diff = self.diff()
        for line in ("+a = 1", "-x = 1", "+x = 2", "+b = 1", "+c = 1"):
            self.assertIn(f"\n{line}\n", diff)
        self.assertNotIn("ignored.py", diff)

    def test_the_diff_leaves_out_what_is_not_code(self) -> None:
        self.put("app.py", "x = 2\n")
        self.put(".claude/plans/feature_2.md", "new plan\n")
        self.assertEqual(self.diff().count("diff --git"), 1)  # the committed plan doesn't look deleted either

    def test_the_diff_starts_where_the_branch_left_the_main_branch(self) -> None:
        main = self.git("branch", "--show-current").strip()
        self.commit("before.py", "")
        self.git("switch", "-q", "-c", "feature")
        self.commit("mine.py", "")
        self.git("switch", "-q", main)
        self.commit("theirs.py", "")
        self.git("switch", "-q", "feature")
        self.assertEqual([line.split()[-1] for line in self.diff().splitlines() if line.startswith("diff")], ["b/mine.py"])

    def test_on_the_main_branch_the_diff_starts_at_origin(self) -> None:
        self.commit("pushed.py", "")
        self.assertEqual(self.diff(), "")  # no origin: since the last commit
        self.git("clone", "-q", "--bare", ".", "../origin.git")
        self.git("remote", "add", "origin", "../origin.git")
        self.git("fetch", "-q", "origin")
        self.commit("local.py", "")
        diff = self.diff()
        self.assertIn("local.py", diff)
        self.assertNotIn("pushed.py", diff)

    def release(self) -> None:
        """A release branch v5.2 on origin with work of others, and a ticket branch made from it with one commit."""
        self.git("branch", "-M", "main")
        self.git("clone", "-q", "--bare", ".", "../origin.git")
        self.git("remote", "add", "origin", "../origin.git")
        self.git("switch", "-q", "-c", "v5.2")
        self.commit("others.py", "")
        self.git("push", "-q", "origin", "main", "v5.2")
        self.git("switch", "-q", "-c", "feature/1")
        self.commit("mine.py", "")

    def files(self) -> list[str]:
        return [line.split()[-1][2:] for line in self.diff().splitlines() if line.startswith("diff")]

    def move_on(self, branch: str, path: str) -> None:
        """Somebody else pushes a commit to this branch."""
        self.git("switch", "-q", branch)
        self.commit(path, "")
        self.git("push", "-q", "origin", branch)
        self.git("switch", "-q", "feature/1")

    def test_a_ticket_branch_made_from_a_release_branch(self) -> None:
        self.release()
        self.assertEqual(self.files(), ["mine.py"])
        self.git("push", "-q", "origin", "feature/1")
        self.assertEqual(self.files(), ["mine.py"])
        self.commit("more.py", "")
        self.assertEqual(self.files(), ["mine.py", "more.py"])
        self.move_on("v5.2", "later.py")
        self.assertEqual(self.files(), ["mine.py", "more.py"])
        self.git("merge", "-q", "--no-edit", "v5.2")
        self.assertEqual(self.files(), ["mine.py", "more.py"])

    def test_a_ticket_branch_without_commits(self) -> None:
        self.release()
        self.git("switch", "-q", "-c", "feature/2", "v5.2")
        self.put("app.py", "x = 2\n")
        self.assertEqual(self.files(), ["app.py"])

    def test_a_hotfix_made_from_main(self) -> None:
        self.release()
        self.git("switch", "-q", "-c", "hotfix", "main")
        self.commit("fix.py", "")
        self.assertEqual(self.files(), ["fix.py"])

    def test_a_branch_that_somebody_built_on_this_one(self) -> None:
        self.release()
        self.git("push", "-q", "origin", "feature/1")
        self.git("switch", "-q", "-c", "feature/2")
        self.move_on("feature/2", "theirs.py")
        self.assertEqual(self.files(), ["mine.py"])
        self.commit("more.py", "")
        self.assertEqual(self.files(), ["mine.py", "more.py"])
        self.git("push", "-q", "origin", "feature/1")
        self.assertEqual(self.files(), ["mine.py", "more.py"])

    def to_staging(self) -> None:
        """Pushes this branch, merges it into the test branch `staging`, and goes on with a new commit, also pushed."""
        this = self.git("branch", "--show-current").strip()
        self.git("push", "-q", "--force", "origin", this)
        self.git("switch", "-q", "-C", "staging", "main")
        self.git("merge", "-q", "--no-ff", "--no-edit", this)
        self.git("push", "-q", "--force", "origin", "staging")
        self.git("switch", "-q", this)
        self.commit("more.py", "")
        self.git("push", "-q", "origin", this)

    def test_a_ticket_merged_into_a_test_branch(self) -> None:
        self.release()
        self.to_staging()
        self.assertEqual(self.files(), ["mine.py", "more.py"])

    def test_an_amended_commit(self) -> None:
        self.release()
        self.git("commit", "-q", "--amend", "-m", "better")
        self.to_staging()
        self.assertEqual(self.files(), ["mine.py", "more.py"])

    def test_a_rebased_branch(self) -> None:
        self.release()
        self.git("push", "-q", "origin", "feature/1")
        self.move_on("v5.2", "later.py")
        self.git("rebase", "-q", "v5.2")
        self.assertEqual(self.files(), ["mine.py"])
        self.to_staging()
        self.assertEqual(self.files(), ["mine.py", "more.py"])

    def test_the_last_commit_amended_after_a_rebase(self) -> None:
        self.release()
        self.commit("second.py", "")
        self.move_on("v5.2", "later.py")
        self.git("rebase", "-q", "v5.2")
        self.git("push", "-q", "origin", "feature/1")
        self.git("push", "-q", "origin", "feature/1:staging")
        self.git("commit", "-q", "--amend", "-m", "better title")
        self.assertEqual(self.files(), ["mine.py", "second.py"])

    def test_a_branch_rebased_before_its_first_commit(self) -> None:
        self.release()
        self.git("switch", "-q", "-c", "feature/2", "v5.2")
        self.move_on("v5.2", "later.py")
        self.git("switch", "-q", "feature/2")
        self.git("rebase", "-q", "v5.2")
        self.commit("two.py", "")
        self.assertEqual(self.files(), ["two.py"])

    def test_a_first_commit_that_was_picked_from_another_branch(self) -> None:
        self.release()
        self.git("switch", "-q", "-c", "feature/2", "v5.2")
        self.git("cherry-pick", "feature/1")
        self.to_staging()
        self.assertEqual(self.files(), ["mine.py", "more.py"])

    def test_a_fresh_clone_that_goes_on_with_the_branch(self) -> None:
        self.release()
        self.git("push", "-q", "origin", "feature/1")
        self.git("clone", "-q", "--branch", "feature/1", "../origin.git", "../clone")
        self.root = self.root.parent / "clone"
        self.assertEqual(self.files(), ["mine.py"])
        self.commit("more.py", "")
        self.git("push", "-q", "origin", "feature/1")
        self.assertEqual(self.files(), ["mine.py", "more.py"])

    def test_known_limit_a_fresh_clone_of_a_ticket_that_was_merged_into_a_test_branch(self) -> None:
        self.release()
        self.to_staging()
        self.git("clone", "-q", "--branch", "feature/1", "../origin.git", "../clone")
        self.root = self.root.parent / "clone"
        self.assertEqual(self.files(), ["more.py"])  # this clone doesn't know that mine.py was made on this branch

    def test_on_no_branch_the_diff_starts_at_main(self) -> None:
        self.release()
        self.git("push", "-q", "origin", "feature/1")
        self.git("switch", "-q", "--detach")
        self.assertEqual(self.files(), ["mine.py", "others.py"])  # too much, but nothing is missing

    def test_a_branch_pushed_before_its_first_commit(self) -> None:
        self.release()
        self.git("switch", "-q", "-c", "feature/2", "v5.2")
        self.git("push", "-q", "origin", "feature/2")
        self.commit("two.py", "")
        self.assertEqual(self.files(), ["two.py"])
        self.git("push", "-q", "origin", "feature/2")
        self.assertEqual(self.files(), ["two.py"])

    def test_it_says_which_commit_the_diff_starts_after(self) -> None:
        self.release()
        self.assertRegex(self.run_tests().stdout, r"starts after this commit: \w+ others\.py\n")
        self.git("update-ref", "-d", "HEAD")
        self.assertIn("starts after this commit: none, all files are new", self.run_tests().stdout)

    def test_git_settings_do_not_change_the_diff(self) -> None:
        self.put(".gitattributes", "app.py diff=secret\n")
        self.put("app.py", "x = 2\n")
        plain = self.diff()
        self.assertIn("+x = 2", plain)
        for setting, value in (("diff.secret.textconv", "true"), ("diff.secret.command", "true"), ("diff.external", "true"),
                               ("diff.noprefix", "true"), ("diff.context", "0"), ("diff.renames", "false"),
                               ("diff.orderFile", "/missing"), ("diff.algorithm", "wrong")):
            with self.subTest(setting=setting):
                self.git("config", setting, value)
                self.assertEqual(self.diff(), plain)
                self.assertTrue((self.root / RECORD).exists())
                self.git("config", "--unset", setting)

    def test_it_says_when_earlier_commits_are_not_in_the_diff(self) -> None:
        self.git("branch", "-M", "main")
        self.git("switch", "-q", "-c", "feature")
        self.commit("mine.py", "")
        self.assertNotIn("NOT in that file", self.run_tests().stdout)
        self.git("clone", "-q", "--bare", ".", "../origin.git")
        self.git("-C", "../origin.git", "symbolic-ref", "HEAD", "refs/heads/main")
        self.git("clone", "-q", "--depth", "1", "--branch", "feature", f"file://{self.root.parent}/origin.git", "../shallow")
        self.assertIn("NOT in that file", self.run_tests("../shallow").stdout)

    def test_the_diff_of_a_repository_without_commits(self) -> None:
        self.git("update-ref", "-d", "HEAD")
        self.assertIn("+x = 1", self.diff())

    def test_a_run_that_is_cut_off_leaves_no_diff_of_older_code(self) -> None:
        self.put("app.py", "x = 2\n")
        self.run_tests()
        self.put("app.py", "x = 3\n")
        self.command("kill -9 $PPID")
        self.assertNotIn("x = 2", self.diff())

    # the question at `git commit`

    def test_green_and_red(self) -> None:
        self.run_tests()
        self.assertTrue(self.question().startswith(GREEN + " (`true`)"))
        self.command("echo '2 failed'; false")
        self.run_tests()
        self.assertTrue(self.question().startswith("Tests: RED, 2 failed"))

    def test_other_code_than_was_tested(self) -> None:
        self.assertTrue(self.question().startswith(NOT_RUN))  # no record
        for change in (lambda: self.put("app.py", "x = 2\n"), lambda: self.put("new.py", ""),
                       lambda: (self.root / "app.py").unlink(), lambda: self.command("true && true")):
            self.run_tests()
            self.assertTrue(self.question().startswith(GREEN))
            change()
            self.assertTrue(self.question().startswith(NOT_RUN))

    def test_what_is_not_code_does_not_count(self) -> None:
        for n, exclude in enumerate((".claude/orchestra/\n", "")):  # also if git doesn't ignore the run's files
            self.put(".git/info/exclude", exclude)
            self.run_tests()
            self.put(".claude/plans/feature_1.md", f"plan\n## Findings {n}\n")
            self.put(".claude/orchestra/state.md", f"{n}")
            self.put("cache/x", f"{n}")
            self.assertTrue(self.question().startswith(GREEN))
            self.assertNotIn("changed file", self.question())

    def test_another_command_when_git_ignores_the_settings(self) -> None:
        self.git("rm", "-q", "--cached", ".claude/orchestra.json")
        self.put(".gitignore", ".claude/orchestra.json\n")
        self.run_tests()
        self.command("true && true")
        self.assertTrue(self.question().startswith(NOT_RUN))

    def test_staging_does_not_change_the_code(self) -> None:
        self.put("new.py", "x")
        self.run_tests()
        self.git("add", "-A")
        self.assertTrue(self.question().startswith(GREEN))

    def test_tests_that_change_the_code(self) -> None:
        self.command("date +%N >> made.txt")
        self.assertIn("Files changed during the run", self.run_tests().stdout)
        self.assertTrue(self.question().startswith(NOT_RUN))

    def test_another_repository(self) -> None:
        self.run_tests()
        other = self.root.parent / "other"
        other.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=other, env=ENV, check=True)
        self.assertTrue(self.question(f"git -C {other} commit -m x").startswith(NOT_RUN))
        for command in (f"cd {other} && git commit -m x", "X=../other; cd $X && git commit -m x",
                        'cd "$(echo ../other)" && git commit -m x', "GIT_DIR=../other/.git git commit -m x",
                        "cd ../oth* && git commit -m x", "cd ../othe? && git commit -m x", "cd ../othe[r] && git commit -m x",
                        "cd ../{other,} && git commit -m x"):
            self.assertTrue(self.question(command).startswith(NOT_RUN), command)

    def test_a_command_that_changes_the_code_before_it_commits(self) -> None:
        self.run_tests()
        for command in ("git switch other && git commit -am x", "git checkout other && git commit --amend -m x",
                        "git reset -q HEAD~1 && git commit -m x", "git switch -c new other && git commit -m x",
                        "git checkout -b new other && git commit -m x", "git switch -C new && git commit -m x",
                        "sort -o app.py app.py && git commit -m x", 'echo "$(sed -i "s/x/y/" app.py)" && git commit -m x',
                        "cat <<E; git commit -m x\n$(rm app.py)\nE", "git -c core.worktree=/tmp commit -m x", "rg --pre ./x y; git commit -m x"):
            self.assertTrue(self.question(command).startswith(NOT_RUN), command)
        for command in ("git switch -c new && git commit -m x", "git checkout -b new && git add -A && git commit -m x",
                        "git branch --show-current && git commit -m x", "git status && git commit -m x", "cd . && git commit -m x", "git -c user.name=x commit -m x", "git commit -m \"$(cat <<'E'\nx\nE\n)\""):
            self.assertTrue(self.question(command).startswith(GREEN), command)

    def test_files_left_out_of_the_commit(self) -> None:
        self.put("app.py", "x = 2\n")
        self.put("new.py", "")
        self.git("add", "app.py")
        self.run_tests()
        self.assertIn("1 changed file is not", self.question())
        self.put("app.py", "x = 3\n")
        self.assertIn("2 changed files are not", self.question())
        self.git("add", "-A")
        self.assertNotIn("changed file", self.question("git commit --allow-empty -m x"))
        for command in ("git add app.py && git commit -m x", "git commit -am x", "git commit --all -m x", "git commit -m x -- app.py",
                        "git commit -m x app.py", "git commit --message=x app.py", "git commit -mtest app.py"):
            self.assertIn("The same command picks the files", self.question(command), command)
        for command in ("git commit -m x -m y", "git commit -sm x", "git commit -mtest", "git commit --author 'a <b>' -F msg"):
            self.assertNotIn("The same command picks the files", self.question(command), command)

    def test_without_a_command_it_says_so(self) -> None:
        for settings in ("{}", "{ broken", "[]"):
            self.put(".claude/orchestra.json", settings)
            self.assertTrue(self.question().startswith("Tests: no full test command set"), settings)

    # nobody else writes the record

    def test_the_record_can_not_be_forged(self) -> None:
        for agent in (None, "reviewer"):
            for tool in ("Write", "Edit"):
                self.assertEqual(self.guard(tool, agent, file_path=str(self.root / RECORD))[0], "deny")
            for command in (f"echo '{{}}' > {RECORD}", "cd .claude/orchestra && echo x > tests.json"):
                self.assertEqual(self.guard("Bash", agent, command=command)[0], "deny", (agent, command))
        for command in (f"cat {RECORD}", f"python3 {HOOKS}/full_tests.py && cat {RECORD}", f"cat {RECORD} | python3 -m json.tool", "echo x > .claude/orchestra/state.md"):
            self.assertEqual(self.guard("Bash", command=command)[0], "allow", command)


if __name__ == "__main__":
    unittest.main()
