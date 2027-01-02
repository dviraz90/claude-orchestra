# orchestra: a guard, a test script and a reviewer for Claude Code

**3.0 isn't released yet.** This page describes `main`, where it is being built ([the plan](PLAN.md)). An install gives the stable 2.1.0.
Coming from 2.1? See [Upgrade from 2.1](#upgrade-from-21).

**What it does**, in a project that has a file `.claude/orchestra.json`:
- **A guard** asks you before `git commit`, `git push` and merging a pull request, and denies them to other agents.
- **A test script** runs all your tests and records the result, and the question at `git commit` shows it, so you don't only have the agent's word.
- **A few rules** at the start of each session: plan first, wait for your approval, test before a commit.
- **A reviewer** that can only read, for risky changes.
- **A command**, [`/orchestra:ticket-pr`](#open-a-pull-request), that opens the pull or merge request.

**What it doesn't do:**
- It doesn't make Claude Code's results better, as far as we could measure: see [Does it help?](#does-it-help)
- It doesn't stop a determined attempt to get around it: see [the known ways](#known-ways-around-it).
- It doesn't ask about installing packages, migrations, deploying or throwing work away. Claude Code's own rules can:
  see [Permission rules to copy](#permission-rules-to-copy).
- It has no team of agents and no start command. Open `claude` as usual.

## Install (once per machine, then it works in every project)

```bash
claude plugin marketplace add dviraz90/claude-orchestra
claude plugin install orchestra@orchestra --scope user
```

This installs 2.1.0, which has [its own README](https://github.com/dviraz90/claude-orchestra/blob/v2.1.0/README.md).
To try 3.0, see below.

### Try a prerelease

Download it once. The [releases page](https://github.com/dviraz90/claude-orchestra/releases) has the newest version:

```bash
git clone --branch v3.0.0-rc.7 https://github.com/dviraz90/claude-orchestra ~/orchestra-rc
```

Then open Claude Code in your project, which needs [the settings file](#use):

```bash
claude --plugin-dir ~/orchestra-rc
```

- **Is it the right version?** `claude --plugin-dir ~/orchestra-rc plugin list` shows it under "Session-only plugins".
  An installed 2.1.0 is listed too, but this session doesn't use it.
- **Is it on in this project?** Ask Claude "What are orchestra's rules in this project?" It should name a plan, your approval and the tests.
- **Every time:** without `--plugin-dir` you get the installed version, if you have one. That is also the way back.
- **A newer prerelease**, for example rc.8: run these, then start Claude Code again.

```bash
git -C ~/orchestra-rc fetch origin tag v3.0.0-rc.8
git -C ~/orchestra-rc checkout v3.0.0-rc.8
```

### Let Claude set it up

Open Claude Code in your project and type:

> Set up orchestra in this project, follow https://github.com/dviraz90/claude-orchestra

The steps for Claude:
1. **Check** that `git`, `python3` (3.10 or newer) and `claude` run. If one doesn't, stop and say so.
2. **Get the newest 3.0 prerelease** into `~/orchestra-rc`, with the commands in [Try a prerelease](#try-a-prerelease).
   `git ls-remote --tags --sort=-v:refname https://github.com/dviraz90/claude-orchestra 'v3*'` lists the versions, newest first. If the folder exists, move it to that version;
   if it is something else or has changes, stop and ask. Don't use `claude plugin install`: it gives 2.1.0.
3. **Find the command that runs all tests** of the project. Show it, say where you found it, and wait for the user's OK. Don't guess: if you can't find it, ask.
4. **Write it** to `.claude/orchestra.json`, as in [Use](#use). If that file exists, show it before you change it.
5. **Ask: only for this user, or for the team?** Only this user: add the file's path from the top of the repository, such as `/.claude/orchestra.json`,
   to the file that `git rev-parse --git-path info/exclude` prints, on a line of its own, and leave `.gitignore` alone.
   Check that `git status` doesn't show the file and `git ls-files .claude/orchestra.json` prints nothing; if not, say so and ask.
   Say that a new git worktree then needs its own copy of the file. The team: leave the file for the user to commit, and say so if git ignores it.
6. **Offer an alias**, and add it to the user's shell startup file only after a yes: `alias claude-orc='claude --plugin-dir ~/orchestra-rc'`
7. **Check:** `claude --plugin-dir ~/orchestra-rc plugin list` shows the new version under "Session-only plugins".
8. **Finish:** commit and push nothing, change no other files, and list what you changed. Then tell the user to close this session, open a new terminal,
   start `claude-orc` or `claude --plugin-dir ~/orchestra-rc` in the project folder, and ask "What are orchestra's rules in this project?"

## Use

Commit a file `.claude/orchestra.json` in your project, with the command that runs all its tests:

```json
{ "full_test_command": "vendor/bin/phpunit" }
```

From then on every session in that project gets a few rules, also after a resume and a compaction: fetch before a ticket and say if the
branch it came from has moved on, write a plan and wait for your approval, [run all tests with a script](#full-test-run) before a commit,
have `orchestra:reviewer` check the change when it touches data, permissions, money, personal data or a shared package, and never commit,
push or merge without your OK. Without the file nothing changes.

The rules are text: Claude can forget one, and nothing enforces the plan or the reviewer.

A committed file turns it on for every colleague who has the plugin. Don't put it in a project that should commit or push unattended.

## Open a pull request

| You type | What happens |
|---|---|
| `/orchestra:ticket-pr` | Opens a pull request (`gh`) or a merge request (`glab`) for this branch, or updates the open one |
| `/orchestra:ticket-pr release/5` | The same, with the target branch you name |

Before that it checks the target, secrets and conflicts, solves the conflicts with you, runs the full tests, shows you the text and waits for your OK.
It never merges. Without `gh` or `glab` you get the link and the text to paste.

Only you can start it; Claude can't. Its steps are text: Claude can skip one, and nothing enforces them except the guard, which asks at the commit
and the push. The guard doesn't ask before the request itself is opened: for that there is a [permission rule](#permission-rules-to-copy).

## The guard

The guard notices the usual ways to push, merge or commit without you. It reads the command text, so it catches mistakes, not a determined
attempt: see [the known ways around it](#known-ways-around-it). For a hard limit, use a protected branch on GitHub or a sandbox.

It is on in every session of a project with `.claude/orchestra.json`, in that folder and the ones below it, also when that file has broken JSON.
If the session started in another folder, for example one above the project, the guard looks at the folder that a command or a file change works in:
the session's folder at that moment, and each `cd` or `git -C` in the command. The rules don't load then, so start Claude Code inside the project.

| What | Main session | Any other agent |
|---|---|---|
| `git commit` | asks you, and says [what the tests said](#full-test-run) | denied |
| `git push`, but not `--dry-run` | asks you | denied |
| Merging a pull request: `gh pr merge`, or `gh api` with `/pulls/N/merge`, `/merges` or GraphQL `mergePullRequest`; on GitLab `glab mr merge` or `accept` | asks you | denied |
| One of these in a command that also names a protected path, such as `.claude/`, `.git/` or `.npmrc` | denied: "run it in a call of its own" | denied |
| Writing the test record, `.claude/orchestra/tests.json`, with a file tool or `>` | denied | denied |
| Changing `.claude/orchestra.json` with a file tool | asks you | asks you |

Everything else is free: `git pull`, a local `git merge`, `git reset --hard`, installing packages, migrations, deploying. For those there are
[permission rules](#permission-rules-to-copy).

**Protected paths** are the ones Claude Code [lists](https://code.claude.com/docs/en/permission-modes). In `bypassPermissions` mode it drops the
guard's question when the same command writes to one of them, so the guard denies that. It looks only at the names, so harmless commands are
denied too: `git add .npmrc && git commit -m x`, or running the test script from `~/.claude/plugins/` and committing in one command. Run those one by one.

With `claude -p` nobody can answer the question, so the command doesn't run.

### Known ways around it

- **Another git command makes the commit:** `git revert`, `git cherry-pick`, `git am`, `git merge`, `git pull`, `git rebase --continue`.
- **A shell in a shell:** `bash -c 'git push'`, `eval 'git push'`, a heredoc for `bash`, `ssh host git push`, `trap 'git push' EXIT`, `function f { git push; }`,
  `coproc git push`, `builtin command git push`.
- **Another program runs it:** a script, `make release`, `xargs git push`, `nice git push`, `setsid`, `stdbuf`, `find -exec`,
  `git submodule foreach git push`, `git subtree push`, `docker compose exec app git push`, Python or Node code. Also `sudo`, `env`, `timeout`, `time` and
  `command` with options of their own: `sudo -u x git push`, `env -u X git push`, `timeout -k 5 60 git push`, `time -p git push`;
  and git with some options of its own: `git --config-env a.b=X push`, `git --attr-source HEAD push`.
- **The command is hidden:** an alias, `G=git; $G push`.
- **The folder is hidden**, when the session started outside the project: `cd $APP && git push`, `cd -- app`, `cd -P app`, `pushd app`,
  `git --git-dir app/.git push`.
- **Other ways to push or merge:** `gh pr -R a/b merge`, `glab mr -R a/b merge`; `glab mr create` with `--fill` or `--push`, which pushes, or with `--auto-merge`; `glab api`; the GitHub API through `curl`; an MCP server for GitHub; `git send-pack`; and `gh api` with the whole
  address in a variable, with `repositories/<id>/…` or a GitHub Enterprise address, with GraphQL as `/graphql` or read from a file, or to turn on auto-merge or
  `mergeBranch`.
- **The test record:** `cp`, `mv`, `tee`, `rm` or a script can write it, and so can `>` with a path through `$PWD` or `~`.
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

Two cases in which that line is wrong:
- **A git pre-commit hook that changes files**, such as a formatter: it runs after the question, so the commit can hold other code than was tested.
  Format before the test run.
- **A git worktree**, when the session started in the main folder: the line says "not run", also right after a green run, and counts the changed files
  of the main folder. Start Claude Code in the worktree itself.

The script also writes the change it tested to `.claude/orchestra/review.diff`, for the reviewer: everything since this branch left the nearest
other branch on `origin`, new files included. So for a ticket branch made from a release branch, it holds only that ticket, whatever the branches
are called. On `main` or `master`, and without other branches on `origin`, it starts at the main branch as last fetched, or at the last commit.
If git can't tell where the branch started, for example in a shallow clone, it holds only what isn't committed yet, and the script says so.

To tell the branch it was made from apart from a branch that somebody built on it, or a test branch it was merged into, the script looks up the first
commit you made on it in this clone (`git reflog`). It prints the commit it starts after, because the start can still be wrong:
- **Too early**, so the diff holds more than your change: on the release branch itself, without a branch checked out, after the ticket is merged into the
  release, and after you merged a third branch into the ticket.
- **Too late**, so commits are missing: when another branch on `origin`, such as `staging`, has commits of the ticket that git's log in this
  clone doesn't show as made on this branch: made in another clone, before you created the branch, or more than 90 days ago.

It has git ignore `.claude/orchestra/`, through `.git/info/exclude`.

The hash covers tracked and new files. It leaves out files that git ignores, such as `.env` or installed packages, changes inside
submodules, `.claude/orchestra/` and `.claude/plans/`.

## The reviewer

`orchestra:reviewer` checks the change after the full tests and before the commit question, when it touches data or a schema, permissions,
money, personal data or the public interface of a shared package, or when you ask for it. It gets the ticket, the plan and
`.claude/orchestra/review.diff`, and nothing about the solution. It answers with one screen: READY, CHECK FIRST, SEND BACK or TOO BIG TO JUDGE,
with six checks. Claude first fixes what it can solve itself, at most two rounds, and then shows you the last screen. READY is no guarantee. Its tools are `Read`, `Grep` and `Glob`, so it can't change anything, and it can't look into
the git history either. The main session decides whether a change is risky, so it can misjudge that.

## Permission rules to copy

For what the guard leaves alone, put rules like these in `.claude/settings.json`. It is an example: adapt it to your project.

```json
{
  "permissions": {
    "deny": ["Edit(**/vendor/**)"],
    "ask": ["Bash(npm install *)", "Bash(composer require *)", "Bash(composer update *)", "Edit(/composer.json)",
            "Edit(/database/migrations/**)", "Bash(php artisan migrate *)", "Bash(git reset --hard *)", "Bash(git clean *)",
            "Bash(terraform apply *)", "Bash(gh pr create *)", "Bash(glab mr create *)"]
  }
}
```

We tried each line in Claude Code 2.1.358 in `bypassPermissions` mode, the mode that asks the least: it asked, or denied. The rules also hold for other agents.
How they are written is in [Claude Code's documentation](https://code.claude.com/docs/en/permissions). They miss more than the guard does:
- **The same thing written differently:** `npm i left-pad` and `git -C . reset --hard` ran without a question. Add a line for each way you use.
- **A file changed by a command:** in that mode `echo x > composer.json` ran without a question, in spite of `Edit(/composer.json)`.

## Does it help?

**Not shown.** Nothing here gives better results than regular Claude Code, as far as we measured:
- The conductor of 2.1, on two small test projects: all passed with and without it, and it cost 3 to 6 times as much. That was one trial each.
- Short working rules, on three larger ones: 9 of 9 passed with them, and 9 of 9 without them, at about the same cost.

The three main rules (write a plan, wait for approval, no commit without your OK) weren't tested: both sides had them in the prompt.
The value of the reviewer wasn't measured. In the comparison no run used one, and every run passed without it. The guard wasn't measured either.
All numbers and their limits are in [evals/RESULTS.md](evals/RESULTS.md).

## Upgrade from 2.1

**To stay on 2.1.0**, which gets no more fixes:

```bash
claude plugin marketplace remove orchestra     # this also removes the plugin
claude plugin marketplace add dviraz90/claude-orchestra@v2.1.0
claude plugin install orchestra@orchestra
```

**To move to 3.0:**
1. Finish the open run on 2.1 first.
2. `/orchestra:conductor` and the specialists are gone. `claude --agent orchestra:conductor`, and a shortcut for it, now fail with "not found".
   Claude Code ignores `"agent": "orchestra:conductor"` in a settings file, but remove that too.
3. If the project has `.claude/orchestra.json`, the guard is now on in **every** session there, not only during a run. Set `full_test_command`,
   or delete the file to keep the guard off.
4. The other keys in that file do nothing any more. The table says what to use instead. At the start of a session Claude is told to name the old keys to you.
5. Delete `.claude/orchestra-owners` and what is left in `.claude/orchestra/`.

| Old key; most also had a form with `extra_` in front | Permission rule instead |
|---|---|
| `approval_paths` | `ask`: `Edit(/composer.json)`, one for each file. That is only the file in the project folder; 2.1 covered every folder below it too |
| `migration_paths` | `ask`: `Edit(/database/migrations/**)` |
| `conductor_only_paths` | `ask` or `deny`: `Edit(/.env)`. A rule holds for the main session too, not only for other agents |
| `composer_commands`, `dependency_commands` | `ask`: `Bash(composer update *)`, `Bash(npm install *)` |
| `migration_commands` | `ask`: `Bash(php artisan migrate *)` |
| `destructive_patterns` | `ask`: `Bash(git reset --hard *)`, `Bash(php artisan db:wipe *)` |
| `deploy_commands` | `ask` or `deny`: `Bash(terraform apply *)`, `Bash(./bin/ship *)` |
| `test_patterns`, `scopes`, `score_bar` | None: they were about the specialists |

The path keys were globs, much like the paths in an `Edit(…)` rule. The command and pattern keys were regular expressions, and a `Bash(…)` rule isn't:
there `*` stands for any text. 2.1 also had lists of its own for all of these, and they are gone too: without rules orchestra no longer asks before
`npm install` or a migration.

## What's inside

| Path | What |
|---|---|
| `agents/reviewer.md` | The reviewer. It can only read |
| `skills/ticket-pr/SKILL.md` | The steps of `/orchestra:ticket-pr` |
| `hooks/orchestra_guard.py` | The guard: a hook that runs before each command and each file change |
| `hooks/session_start.py` | Gives a session the rules |
| `hooks/full_tests.py` | Runs the full tests, records the result and writes the diff for the reviewer |
| `tests/` | Tests: `python3 -m unittest discover -s tests` |
| `.github/workflows/ci.yml` | CI: all tests on Python 3.10 and 3.13, and a check of the plugin files |
| `evals/` | Test projects with hidden acceptance tests, a runner and a grader (see `evals/README.md`) |

## Done criteria for every change

- [ ] New tests fail before the change and pass after it; `python3 -m unittest discover -s tests` passes
- [ ] `claude plugin validate .` passes and CI is green on Python 3.10 and 3.13
- [ ] One PR into `main`; a change to the plugin itself bumps the version (see [Versioning](#versioning))
- [ ] Only the changes that are needed
- [ ] No existing fixture or hidden test changed to make a trial pass
- [ ] Merging and paid trials only with the owner's OK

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
