"""Tests for hooks/orchestra_guard.py. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import json
import os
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
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()  # /var -> /private/var on macOS
        (self.root / ".claude" / "orchestra").mkdir(parents=True)
        (self.root / "src").mkdir()
        self.settings = self.root / ".claude" / "orchestra.json"
        self.settings.write_text('{"full_test_command": "true"}')

    def answer(self, tool: str, agent: str | None = None, folder: str = ".", **tool_input: str) -> tuple[str, str]:
        data = {"hook_event_name": "PreToolUse", "cwd": str(self.root / folder), "session_id": "s", "tool_name": tool,
                "tool_input": tool_input, **({"agent_type": agent, "agent_id": "a"} if agent else {})}
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        out = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(data), capture_output=True, text=True, env=env, check=True)
        given = json.loads(out.stdout)["hookSpecificOutput"] if out.stdout.strip() else {}
        return given.get("permissionDecision", "allow"), given.get("permissionDecisionReason", "")

    def check(self, main: str, other: str, *commands: str) -> None:
        """What the main session gets for these commands, and what another agent gets."""
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(self.answer("Bash", command=command)[0], main)
                self.assertEqual(self.answer("Bash", "Explore", command=command)[0], other)


class WhenItIsOn(GuardCase):
    def test_only_in_a_project_with_the_file(self) -> None:
        self.assertEqual(self.answer("Bash", folder="src", command="git push")[0], "ask")
        self.settings.write_text("{ broken")
        self.assertEqual(self.answer("Bash", command="git push")[0], "ask")
        self.settings.unlink()
        self.check("allow", "allow", "git push", "git commit -m x", "gh pr merge 5")

    def test_a_session_started_as_an_agent_is_the_main_session(self) -> None:
        data = {"cwd": str(self.root), "tool_name": "Bash", "tool_input": {"command": "git push"}, "agent_type": "mine"}
        out = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(data), capture_output=True, text=True, check=True).stdout
        self.assertIn('"ask"', out)

    def test_a_call_it_can_not_check(self) -> None:
        for agent, want in ((None, "ask"), ("Explore", "deny")):
            decision, reason = self.answer("Bash", agent, command="cd 'a\0b' && echo x > y")
            self.assertEqual(decision, want)
            self.assertIn("could not check", reason)


class FromAFolderAbove(GuardCase):
    """The session started above the project, or in another project: the guard looks at the folder that a call works in."""

    def setUp(self) -> None:
        super().setUp()
        self.above = self.root
        self.root = self.above / "app"
        (self.above / ".claude").rename(self.above / "old")
        (self.root / "src").mkdir(parents=True)
        (self.above / "old").rename(self.root / ".claude")
        (self.above / "other").mkdir()

    def answer(self, tool: str, agent: str | None = None, folder: str = "..", **tool_input: str) -> tuple[str, str]:
        data = {"cwd": os.path.normpath(self.root / folder), "tool_name": tool, "tool_input": tool_input, **({"agent_id": "a"} if agent else {})}
        out = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(data), capture_output=True, text=True, check=True,
                             env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.above), "HOME": str(self.above)})
        given = json.loads(out.stdout)["hookSpecificOutput"] if out.stdout.strip() else {}
        return given.get("permissionDecision", "allow"), given.get("permissionDecisionReason", "")

    def test_after_moving_into_the_project(self) -> None:
        for folder in (".", "src"):
            self.assertEqual(self.answer("Bash", folder=folder, command="git push")[0], "ask")
            self.assertEqual(self.answer("Bash", "Explore", folder, command="git push")[0], "deny")

    def test_a_command_that_goes_there_itself(self) -> None:
        (self.above / "x" / "x").mkdir(parents=True)
        (self.above / "x" / "x" / ".claude").symlink_to(self.root / ".claude")
        self.check("ask", "deny", "cd x && cd x && git push", "cd app && git push", "cd app/src && git commit -m x", f"cd {self.root}; gh pr merge 5", "(cd app && git push)", "cd ~/app && git push",
                   "cd other && cd ../app && git push", "git -C app push", "git -C app/src commit -m x", 'cd "app" && git add . && git commit -m x')

    def test_a_cd_in_parentheses_ends_there(self) -> None:
        self.check("ask", "deny", "(cd other && git status); cd app && git push", "(cd other && ls)\n(cd app && git push)", "(cd other); git -C app push",
                   "(cd other && ls); (cd nowhere); cd app/src && git push", "cd .. && (cd %s/other && ls) && (cd %s/app && git push)" % (2 * (self.above.name,)),
                   f"cd {'n' * 300}; cd app && git push")

    def test_other_folders_stay_free(self) -> None:
        self.check("allow", "allow", "git push", "cd other && git push", "git -C other push", "cd app && git status", "cd nowhere && git push",
                   "cd 'a\0b' && git push", "echo cd app && git push")

    def test_a_very_long_command(self) -> None:
        for text in ("cd a; " * 20000, "cd .; " * 20000, "cd " + "a/" * 50000, "$(" * 60000, "git -C a status; " * 7000):
            start = time.monotonic()
            self.assertEqual(self.answer("Bash", command=text)[0], "allow", text[:9])
            self.assertLess(time.monotonic() - start, 5, text[:9])
        self.assertEqual(self.answer("Bash", command="cd nowhere; " * 10000 + "cd app && git push")[0], "ask")

    def test_known_ways_around_it(self) -> None:
        """The README lists these."""
        self.check("allow", "allow", "cd $APP && git push", "cd -- app && git push", "cd -P app && git push", "pushd app && git push", "git --git-dir app/.git push")

    def test_the_two_files(self) -> None:
        for name, want in (("orchestra.json", "ask"), ("orchestra/tests.json", "deny"), ("settings.json", "allow")):
            self.assertEqual(self.answer("Write", file_path=str(self.root / ".claude" / name))[0], want, name)
        self.assertEqual(self.answer("Bash", command="cd app && echo x > .claude/orchestra/tests.json")[0], "deny")

    def test_what_the_tests_said(self) -> None:
        def run(*command: str) -> None:
            subprocess.run(command, cwd=self.root, check=True, capture_output=True, env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.above)})
        for command in (["init", "-q"], ["config", "user.email", "a@example.com"], ["config", "user.name", "a"], ["add", "."]):
            run("git", *command)
        run(sys.executable, str(GUARD.with_name("full_tests.py")))
        for command in ("cd app && git commit -m x", "cd app && git add . && git commit -m x"):
            self.assertIn("Tests: green on exactly this code", self.answer("Bash", command=command)[1])
        subprocess.run(["git", "init", "-q", str(self.above / "other")], check=True)
        self.assertIn("not run on this code", self.answer("Bash", folder="../other", command="(cd ../app); git commit -m x")[1])
        subprocess.run(["git", "init", "-q", str(self.above / "src")], check=True)  # there is an app/src too
        self.assertIn("not run on this code", self.answer("Bash", command="(cd app && git status); cd src && git commit -m x")[1])
        (self.above / "link").symlink_to(self.above / "src" / "deep")
        (self.above / "src" / "deep").mkdir()
        self.assertIn("not run on this code", self.answer("Bash", folder="../link", command="(cd ../../app); git commit -m x")[1])


class PushCommitMerge(GuardCase):
    def test_plain_forms(self) -> None:
        self.check("ask", "deny", "git push", "git push origin x", "git push --force", "git commit -m x", "git commit --amend --no-edit",
                   "gh pr merge 5", "git add a.py && git commit -m x", "git commit -m x && git push", "git commit -m x\ngit push -u origin x",
                   "git -C . push", "git -C $(pwd) push", "git -c user.name=x commit -m x", "git --no-pager push", "/usr/bin/git push",
                   "git \\\n  push", "'git' push", "cd src && git push", "ls; git push", "true || git push", "ls | git commit -F -", "sleep 1 & git push",
                   "GIT_TRACE=1 git push", "env A=1 git push", "sudo git push", "nohup git push", "timeout 60 git push", "git push 2>&1 | tail -3")

    def test_inside_loops_conditions_and_substitutions(self) -> None:
        self.check("ask", "deny", "if true; then git push; fi", "if ! git push; then ls; fi", "for i in 1 2; do git push; done",
                   "while true; do git push; done", "{ git push; }", "(git push)", "(cd src && git push)", "echo $(git push)", "echo `git push`",
                   'echo "$(git push)"', 'X="$(git push)"', "echo $(ls; git push)",
                   "if git diff --quiet; then echo none; else git commit -am x; fi")

    def test_quotes_and_substitutions_in_each_other(self) -> None:
        self.check("ask", "deny", 'out="$(git push origin "$B" 2>&1)"', 'out="$(git commit -m "x")"; echo "$out"',
                   'echo "$(git push origin "$(git branch --show-current)")"', 'echo "$(git push origin $(git branch))"', "echo $(ls $(git push))",
                   'echo "a $(echo "b $(git push)")"', 'echo "`git push`"', "echo `echo \\`git push\\``", 'echo "$(echo \')\'; git push)"',
                   "echo $'it\\'s'; git push; echo $'it\\'s'", "cat <<E\nIt's $(git push)\nE", 'echo "$((1+$(git push)))"', 'echo "x) $(git push)"')
        self.check("allow", "allow", "echo '$(git push)'", 'echo "\\$(git push)"', 'echo "$(echo "git push")"', "cat <<'E'\n$(git push)\nE",
                   'echo "$(echo \'git push\')"', "echo $'a\\'; git push'", 'echo "$(ls) git push"', "cat <<E\ngit push $(ls)\nE")

    def test_a_very_long_command(self) -> None:
        for text in ("$(a) " * 25000, "`a` " * 25000, "<<" + "a" * 100000, "a << b\n" * 15000, '"$(ls)" \'x\';' * 9000, "$(" * 60000, "x\"" * 50001):
            start = time.monotonic()
            self.assertEqual(self.answer("Bash", command=text[:120000] + "\ngit push")[0], "ask", text[:9])
            self.assertLess(time.monotonic() - start, 5, text[:9])

    def test_a_message_from_a_heredoc(self) -> None:
        self.check("ask", "deny", "git commit -F - <<'E'\nAdd x -> y; rm the old one\n\nIt's done\nE", "cat <<'E' | git commit -F -\nAdd x\nE",
                   'git commit -m "$(cat <<\'EOF\'\nDon\'t `git push` -> now (it\'s "x")\nEOF\n)"', "cat > a.txt <<'E'\nx\nE\ngit push",
                   "git add a.py; git commit -m it's")

    def test_everyday_commands_stay_free(self) -> None:
        self.check("allow", "allow", "git status && git diff --stat", "git add -A", "git pull", "git pull --rebase origin main", "git merge main",
                   "git merge --abort", "git fetch origin", "git switch -c x", "git checkout main", "git stash", "git stash push", "git rebase main",
                   "git restore a.py", "git reset --hard", "git push --dry-run", "git push -n origin x", "git log --oneline -5", "git config push.default current",
                   "git log --grep push", "git show commit", "gh pr view 5", "gh pr create --fill", "gh pr checks 5", "gh run list",
                   "npm install x", "composer require a/b", "php artisan migrate", "docker compose exec app vendor/bin/phpunit",
                   "rm notes.txt", "echo x > .claude/plans/a.md", "sed -i s/a/b/ .npmrc", "python3 -m pytest -q 2>&1 | tail -5")

    def test_text_that_only_mentions_them(self) -> None:
        self.check("allow", "allow", "echo 'git push'", 'echo "git push"', "echo git push", 'grep -rn "git commit" src', "grep 'gh pr merge' README.md",
                   "cat > a.sh <<'E'\ngit push\nE", "cat > a.md <<EOF\nRun `x`:\ngit commit -m x\nEOF", "ls # git push", "echo 'a; git push; b'",
                   'python3 -c "print(1); git = 2"', "cat <<-E > a\n\tgit push\n\tE", "sed -n '/git push/p' a.sh", "cat git push")

    MERGES = ("gh pr merge 5", "gh api -X PUT repos/a/b/pulls/5/merge", "gh api -XPUT repos/a/b/pulls/5/merge",
              "gh api --method PUT /repos/a/b/pulls/5/merge", "gh api repos/a/b/pulls/5/merge --method=PUT -f merge_method=squash",
              "gh api -iX put repos/a/b/pulls/5/merge", "gh api -X PUT repos/{owner}/{repo}/pulls/5/merge",
              "gh api -X PUT 'repos/a/b/pulls/5/merge?x=1'", "gh api -X PUT https://api.github.com/repos/a/b/pulls/5/merge",
              "gh api -X PUT $R/pulls/5/merge", "gh api -X PUT repos/a/b/pulls/$N/merge", "gh api -X=PUT repos/a/b/pulls/5/merge",
              "gh api -X POST repos/a/b/merges -f base=main -f head=x", "gh api repos/a/b/merges -f base=main -f head=x",
              "gh api repos/a/b/merges --input body.json", "gh api repos/a/b/merges -f base=main",
              "gh api repos/a/b/merges -if base=main", "gh api $R/merges -f base=main",
              "gh api -X PUT repos/$REPO/pulls/5/merge", 'gh api -X PUT "repos/$GITHUB_REPOSITORY/pulls/5/merge"',
              "gh api -X PUT repos/${REPO}/pulls/5/merge", "gh api repos/$REPO/merges -f base=main",
              "gh api -X PUT repos/$(gh repo view --json nameWithOwner -q .nameWithOwner)/pulls/5/merge",
              "gh api graphql -f query='mutation { mergePullRequest(input: {pullRequestId: \"x\"}) { clientMutationId } }'",
              "gh api graphql -F id=x -f query='mutation($id: ID!) {\n  m: mergePullRequest(input: {pullRequestId: $id}) { clientMutationId }\n}'",
              "gh api --raw-field=query='mutation { mergePullRequest(input: {}) { clientMutationId } }' graphql", "gh api -X $M repos/a/b/pulls/5/merge",
              "cd src && gh api -X PUT repos/a/b/pulls/5/merge")
    FREE = ("gh api graphql -f query='{ repository(owner: \"a\", name: \"b\") { pullRequest(number: 5) { merged mergeable } } }'",
            "gh api graphql -f query='mutation { addComment(input: {}) { clientMutationId } }'", "grep -rn mergePullRequest src",
            "gh api -X DELETE repos/a/b/git/refs/heads/fix/merges", "gh api -X PUT repos/a/b/contents/docs/merges -f message=x",
            "gh api -X PATCH repos/a/merges -f description=x",
            "gh api repos/a/b/pulls/5", "gh api repos/a/b/pulls/5/merge", "gh api -X GET repos/a/b/pulls/5/merge",
            "gh api -XGET repos/a/b/pulls/5/merge -f x=1", "gh api repos/a/b/pulls?state=open --jq '.[].merged_at'",
            "gh api -X PATCH repos/a/b/pulls/5 -f body=x", "gh api repos/a/b/issues/5/comments -f body='see repos/a/b/pulls/5/merge'",
            "gh api -X POST repos/a/b/issues -f title=merge", "gh api -X PUT repos/a/b/pulls/5/merge-notes",
            "gh api -X PUT repos/a/b/contents/pulls/5/merge.md", "echo 'gh api -X PUT repos/a/b/pulls/5/merge'")

    def test_merging_through_the_api(self) -> None:
        self.check("ask", "deny", *self.MERGES)
        self.check("allow", "allow", *self.FREE)

    def test_merging_on_gitlab(self) -> None:
        self.check("ask", "deny", "glab mr merge 5", "glab mr merge", "glab mr accept 5", "glab mr merge 5 --auto-merge=false --yes",
                   "cd src && glab mr merge 5", "GITLAB_HOST=x glab mr merge 5", "/usr/bin/glab mr merge 5")
        self.check("allow", "allow", "glab mr view 5", "glab mr list --source-branch merge", "glab mr create --title merge --yes", "glab mr update 5 --title merge",
                   "glab issue view 5", "echo glab mr merge 5", "grep 'glab mr merge' README.md")

    def test_known_ways_around_it(self) -> None:
        """The README lists these. A test, so that the list stays true."""
        self.check("allow", "allow", "bash -c 'git push'", "eval 'git push'", "bash <<'E'\ngit push\nE", "echo push | xargs git", "nice git push",
                   "gh pr -R a/b merge 5", "G=git; $G push", "git -c alias.p=push p", "bash release.sh", "sudo -u x git push",
                   "git revert HEAD", "git cherry-pick x", "git am x.patch", "git rebase --continue", "timeout -k 5 60 git push", "env -u X git push",
                   "time -p git push", "setsid git push", "git submodule foreach git push", "trap 'git push' EXIT", "function f { git push; }", "coproc git push", "builtin command git push",
                   "gh api -X PUT $URL", "gh api -X PUT repositories/1/pulls/5/merge", "gh api /graphql -f query='mutation { mergePullRequest }'",
                   "glab mr -R a/b merge 5", "glab api -X PUT projects/1/merge_requests/5/merge", "glab mr create --fill --auto-merge", "glab mr create --fill",
                   "git --config-env a.b=X push", "git --attr-source HEAD push", "echo x > $PWD/.claude/orchestra/tests.json")


class ProtectedPaths(GuardCase):
    """In bypassPermissions mode the question gets lost when the same command writes to one of Claude Code's protected paths."""

    def test_denied_next_to_a_protected_path(self) -> None:
        for path in (".claude/m.txt", ".git/info/exclude", ".config/git/config", ".vscode", ".idea/x", ".husky/pre-commit", ".cargo/config.toml",
                     ".devcontainer/x", ".yarn/x", ".mvn/x", "app/.claude/x", "~/.bashrc", ".zshrc", ".profile", ".envrc", ".gitconfig", ".gitmodules",
                     ".npmrc", ".yarnrc.yml", ".pnp.cjs", ".pnp.loader.mjs", ".pnpmfile.cjs", "bunfig.toml", ".bunfig.toml", ".bazelrc",
                     ".pre-commit-config.yaml", "lefthook.yml", ".lefthook.yaml", "gradle/wrapper/gradle-wrapper.properties",
                     "maven-wrapper.properties", ".devcontainer.json", ".ripgreprc", "pyrightconfig.json", ".mcp.json", ".claude.json",
                     "remote-settings.json", ".NPMRC"):
            with self.subTest(path=path):
                decision, reason = self.answer("Bash", command=f"git commit -m x && echo 1 > {path}")
                self.assertEqual(decision, "deny")
                self.assertIn("in a call of its own", reason)

    def test_however_it_is_written(self) -> None:
        self.check("deny", "deny", 'git commit -m x && echo 1 > ".npmrc"', "git commit -m x; sed -i s/a/b/ '.npmrc'", "touch .npmrc; git push",
                   "git commit -m x; cp a .claude/b", "git commit -m x >.claude/log", "git push 2>.git/log", "git push &> .claude/log",
                   "git commit -m x; git diff --output=.claude/a", 'git commit -m x; echo "$(tee .claude/a)"', "cd .claude && git commit -m x",
                   "git commit -m x; bash -c 'echo x > .claude/a'", "git commit -m x; python3 -c \"open('.npmrc', 'w')\"", "A=.npmrc; git commit -m x; cp x $A",
                   "gh pr merge 5 && echo x > .claude/a", "git commit -m x; cp a {.claude,b}", "git add .npmrc && git commit -m x")

    def test_other_files_only_ask(self) -> None:
        self.check("ask", "deny", "git add a.py && git commit -m x && echo done > notes.txt", "rm notes.txt; git commit -m x", "python3 build.py; git push",
                   "git add .gitignore .github && git commit -m x", "git commit -F .claude/orchestra/m.txt", "git commit -m 'change .npmrc'",
                   "git commit -m x -- .npmrc", f"cd {self.root}/.claude/worktrees/w && git commit -m x", "git add my.claude.txt && git commit -m x")


class Files(GuardCase):
    RECORD = ".claude/orchestra/tests.json"

    def test_the_settings_file(self) -> None:
        for tool, key in (("Write", "file_path"), ("Edit", "file_path"), ("NotebookEdit", "notebook_path")):
            self.assertEqual(self.answer(tool, **{key: str(self.settings)})[0], "ask")
            self.assertEqual(self.answer(tool, **{key: str(self.root / self.RECORD)})[0], "deny")
        self.assertEqual(self.answer("Edit", folder="src", file_path="../.claude/orchestra.json")[0], "ask")
        for path in ("src/a.py", ".claude/settings.json", "CLAUDE.md", "composer.json", ".claude/orchestra/notes.md"):
            self.assertEqual(self.answer("Write", file_path=str(self.root / path))[0], "allow", path)

    def test_a_redirect_into_the_record(self) -> None:
        self.check("deny", "deny", f"echo x > {self.RECORD}", f"echo x >> '{self.RECORD}'", f"echo x >{self.RECORD}", f"echo x >| {self.RECORD}",
                   "cd .claude && echo x > orchestra/tests.json", f"cat > {self.RECORD} <<'E'\n{{}}\nE", f"python3 x.py &> {self.RECORD}",
                   f"echo x > {self.root}/{self.RECORD}", f"echo x >& {self.RECORD}", f"(cd src); echo x > {self.RECORD}",
                   f'echo "$(echo "x" > {self.RECORD})"', f"echo x > .claude/../{self.RECORD}")
        self.check("allow", "allow", f"cat {self.RECORD}", f"jq . < {self.RECORD}", "echo x > src/tests.json", f"echo '> {self.RECORD}'")


if __name__ == "__main__":
    unittest.main()
