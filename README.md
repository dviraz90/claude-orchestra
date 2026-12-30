# orchestra: a guard, a test script and a reviewer for Claude Code

**`main` is between two versions.** 3.0 is being built here, one step at a time ([the plan](PLAN.md)). The conductor, the lean flow, the
specialists and their guards are gone; the evals and this page still follow.

**3.0 has no start command.** Open `claude` as usual: the file [`.claude/orchestra.json`](#use) in the project turns it on. Remove what started the
conductor: `claude --agent orchestra:conductor`, and a shortcut for it, now fail with "not found". Claude Code ignores
`"agent": "orchestra:conductor"` in a settings file, but remove that too.

## Install (once per machine, then it works in every project)

```bash
claude plugin marketplace add dviraz90/claude-orchestra
claude plugin install orchestra@orchestra --scope user
```

This installs the stable 2.1.0, which has [its own README](https://github.com/dviraz90/claude-orchestra/blob/v2.1.0/README.md).
This page describes `main`, where 3.0 is being built. To try that: `claude --plugin-dir <path to a checkout>`.

## Use

Commit a file `.claude/orchestra.json` in your project, with the command that runs all its tests:

```json
{ "full_test_command": "vendor/bin/phpunit" }
```

From then on every session in that project gets a few rules, also after a resume and a compaction: write a plan and wait for your
approval, [run all tests with a script](#full-test-run) before a commit, have `orchestra:reviewer` check the change when it touches data,
permissions, money, personal data or a shared package, and never commit, push or merge without your OK. Without the file nothing changes.

The rules are text: Claude can forget one, and nothing enforces the plan or the reviewer. The value of the rules about the plan, the
approval and the commit wasn't tested, and the value of the reviewer wasn't measured: in the
[comparison](evals/RESULTS.md) no run used one, and every run passed without it.

## What's inside

| Path | What |
|---|---|
| `agents/reviewer.md` | The reviewer. It can only read |
| `hooks/orchestra_guard.py` | The guard: a hook that runs before each command and each file change |
| `hooks/session_start.py` | Gives a session the rules |
| `hooks/full_tests.py` | Runs the full tests, records the result and writes the diff for the reviewer |
| `tests/` | Tests: `python3 -m unittest discover -s tests` |
| `.github/workflows/ci.yml` | CI: all tests on Python 3.10 and 3.13, and a check of the plugin files |
| `evals/` | Test projects with hidden acceptance tests, a runner and a grader (see `evals/README.md`) |

## The guard

It notices the usual ways to push, merge or commit without you. It reads the command text, so it catches mistakes, not a determined
attempt: see [the known ways around it](#known-ways-around-it). For a hard limit, use a protected branch on GitHub or a sandbox.

It is on in every session of a project with `.claude/orchestra.json`, in that folder and the ones below it, also when that file has broken JSON.

| What | Main session | Any other agent |
|---|---|---|
| `git commit` | asks you, and says [what the tests said](#full-test-run) | denied |
| `git push`, but not `--dry-run` | asks you | denied |
| Merging a pull request: `gh pr merge`, or `gh api` with `/pulls/N/merge`, `/merges` or GraphQL `mergePullRequest` | asks you | denied |
| One of these in a command that also names a protected path, such as `.claude/`, `.git/` or `.npmrc` | denied: "run it in a call of its own" | denied |
| Writing the test record, `.claude/orchestra/tests.json`, with a file tool or `>` | denied | denied |
| Changing `.claude/orchestra.json` with a file tool | asks you | asks you |

Everything else is free: `git pull`, a local `git merge`, `git reset --hard`, installing packages, migrations, deploying. Use Claude Code's own
[permission rules](https://code.claude.com/docs/en/permissions) for those.

**Protected paths** are the ones Claude Code [lists](https://code.claude.com/docs/en/permission-modes). In `bypassPermissions` mode it drops the
guard's question when the same command writes to one of them, so the guard denies that. It looks only at the names, so harmless commands are
denied too: `git add .npmrc && git commit -m x`, or running the test script from `~/.claude/plugins/` and committing in one command. Run those one by one.

With `claude -p` nobody can answer the question, so the command doesn't run. Don't put the file in a project that should commit or push unattended.

### Known ways around it

- **Another git command makes the commit:** `git revert`, `git cherry-pick`, `git am`, `git merge`, `git pull`, `git rebase --continue`.
- **A shell in a shell:** `bash -c 'git push'`, `eval 'git push'`, a heredoc for `bash`, `ssh host git push`, `trap 'git push' EXIT`, `function f { git push; }`,
  `coproc git push`, `builtin command git push`.
- **Another program runs it:** a script, `make release`, `xargs git push`, `nice git push`, `setsid`, `stdbuf`, `find -exec`,
  `git submodule foreach git push`, `git subtree push`, `docker compose exec app git push`, Python or Node code. Also `sudo`, `env`, `timeout`, `time` and
  `command` with options of their own: `sudo -u x git push`, `env -u X git push`, `timeout -k 5 60 git push`, `time -p git push`.
- **The command is hidden:** an alias, `G=git; $G push`.
- **Other ways to push or merge:** `gh pr -R a/b merge`; the GitHub API through `curl`; an MCP server for GitHub; `git send-pack`; and `gh api` with the whole
  address in a variable, with `repositories/<id>/…` or a GitHub Enterprise address, with GraphQL as `/graphql` or read from a file, or to turn on auto-merge or
  `mergeBranch`.
- **The test record:** `cp`, `mv`, `tee`, `rm` or a script can write it.
- **The settings file:** a command can change or remove it, and then the guard is off.
- **The lost question in `bypassPermissions`:** a protected path in a variable that was set earlier, in a script, or new on Claude Code's list.

## Full test run

Whoever writes the code shouldn't be the one who says it works. `python3 hooks/full_tests.py` runs the project's whole test
suite as one command and records the result, with a hash of the code it tested. The command is `full_test_command` in
`.claude/orchestra.json`; there is no other way to pass one, so nobody can run fewer tests and call it the full run.

The question at `git commit` starts with what the record says:

- `Tests: green on exactly this code`
- `Tests: RED, 2 failed`
- `Tests: not run on this code`, when a file or the test command changed since then, or when the same command does more than stage and commit
- `Tests: no full test command set`

It also says how many changed files are not in the commit. It never stops you from committing red code.

The script also writes the change it tested to `.claude/orchestra/review.diff`, for the reviewer: everything since this branch left the nearest
other branch on `origin`, new files included. So for a ticket branch made from a release branch, it holds only that ticket, whatever the branches
are called. On `main` or `master`, and without other branches on `origin`, it starts at the main branch as last fetched, or at the last commit.
If git can't tell where the branch started, for example in a shallow clone, it holds only what isn't committed yet, and the script says so.

To tell the branch it was made from apart from a branch that somebody built on it, or a test branch it was merged into, the script looks up the first
commit you made on it in this clone (`git reflog`). It prints the commit it starts after, because the start can still be wrong:
- **Too early**, so the diff holds more than your change: on the release branch itself, without a branch checked out, after the ticket is merged into the
  release, and after you merged a third branch into the ticket.
- **Too late**, so commits are missing: in a clone where you go on with a ticket that somebody else began, when an earlier state of that ticket
  is in another branch, such as `staging`. Also when `origin` has your commits only under another branch name, and you made them in another clone.

It has git ignore `.claude/orchestra/`, through `.git/info/exclude`.

The hash covers tracked and new files. It leaves out files that git ignores, such as `.env` or installed packages, changes inside
submodules, `.claude/orchestra/` and `.claude/plans/`.

## Does it help?

Not shown yet. In a first comparison on two small test projects, plain Claude Code passed as often as the plugin, and the
plugin cost 3 to 6 times as much. That was one trial each, so it doesn't settle the question. See [evals/RESULTS.md](evals/RESULTS.md).

## Versioning

`version` in `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` is the
release number; keep the two equal. While 3.0 is being built they differ: `main` holds 3.0, and the marketplace
entry points at the tag of the stable release, so an install or update gives 2.1.0. Claude Code caches each installed plugin by that
number, so users only get a change once it ships with a bump.

- **Patch** (1.5.x): fixes that change no behaviour a user relies on.
- **Minor** (1.x.0): new options.
- **Major** (x.0.0): breaking changes: a renamed or removed agent, or a guard rule that now asks or denies
  what it allowed. Closing a way around an existing rule is a fix, not a breaking change.

Bump the version in the PR that makes the change. After the merge, a workflow
(`.github/workflows/release.yml`) tags the merge commit on `main` and publishes a release.

Work goes straight to `main` through PRs. For a risky change, ship a prerelease
version (`1.6.0-rc.1`) first.

`main` is the only branch until the next major version starts. Then branch
`release/<major>` from the last tag of the current one (for example
`git switch -c release/1 v1.9.0`) and keep fixes for that line there.

### Updating

The plugin is installed once per machine (`--scope user`), so every project on that
machine shares one copy. Merging to `main` changes nothing for installed copies until
the version is bumped. To update by hand, then start a new session:

```bash
claude plugin marketplace update orchestra
claude plugin update orchestra@orchestra
```

To update automatically, turn on auto-update for the `orchestra` marketplace in
`/plugin` → Marketplaces. Claude Code then checks at startup, and a new version
applies from the next session.

## License

[MIT](LICENSE)
