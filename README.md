# orchestra: conductor plugin for Claude Code

This plugin implements the *Conductor operation schema*. The main session acts as the
**conductor**. It plans, briefs the specialists, checks their work by re-running each
report's deciding check, and is the only one that talks to you. Specialists message each
other directly (agent teams) so the work does not wait on the conductor.

## Install (once per machine, then it works in every project)

```bash
claude plugin marketplace add dviraz90/claude-orchestra
claude plugin install orchestra@orchestra --scope user
```

This installs the stable 2.1.0, which has [its own README](https://github.com/dviraz90/claude-orchestra/blob/v2.1.0/README.md).
This page describes `main`, where 3.0 is being built. To try that: `claude --plugin-dir <path to a checkout>`.

Optional: turn on agent teams so specialists can message each other directly. In
`~/.claude/settings.json`:

```json
{ "env": { "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1" } }
```

Without teams, the conductor uses ordinary subagents and passes the handovers along itself.

## Use

Start Claude as the conductor:

```bash
claude --agent conductor
```

Then type what you want, in your own words: a ticket (`1234`, `deliver 1234`), a bug
("the cart total is wrong after a discount"), a feature, a question about the code, a review
request. The conductor picks the workflow or specialist for it and says which before it starts.
Work with no ticket runs under a label such as `bug-20261222-cart-total`, which you can use
later to pick it up again.

If you have your own agent called `conductor`, use `claude --agent orchestra:conductor`. To
start as the conductor with plain `claude`, add `"agent": "orchestra:conductor"` to a project's
`.claude/settings.json` (that project only) or to `~/.claude/settings.json` (every project).
For a `claude --conductor` shortcut, add this to `~/.zshrc` or `~/.bashrc`:

```bash
claude() {
  if [ "$1" = "--conductor" ]; then shift; command claude --agent orchestra:conductor "$@"
  else command claude "$@"; fi
}
```

In any session you can also run a ticket with the slash command:

```
/orchestra:conductor 1234
```

The conductor finds where the ticket stands and carries on from there: plan, build, test,
review, commit, final check, close. It stops for you twice: to approve the plan, and to OK the
commit. It also stops when something goes wrong. Run the same command again to pick up an
unfinished ticket.

To run only one step, name it:

```
/orchestra:conductor plan 1234
/orchestra:conductor deliver 1234          # mode picked automatically: lite, team or sequence
/orchestra:conductor bugfix 1240 --lite
/orchestra:conductor ready 1234
/orchestra:conductor close 1234
/orchestra:conductor feedback 1234
```

**The lean flow** (new in 3.0, still being measured) is a cheaper way to take one ticket from plan to commit:

```
/orchestra:lean 1234
```

The main session does the work itself. One independent reviewer checks the diff, [a script](#full-test-run) runs the
full tests, and you approve the plan and the commit. For risky work, such as money, permissions or data, the reviewer checks the plan
too. A small, safe fix goes without a plan and a reviewer.

The plan lives in `.claude/plans/feature_<ticket>.md`. File ownership for builders is in
`.claude/orchestra-owners`. Run state is in `.claude/orchestra/` (the conductor excludes this
folder from git locally).

## What's inside

| Path | What |
|---|---|
| `skills/conductor/` | The conductor: modes, gates, roster, routing, workflows, brief/report formats |
| `skills/lean/` | The lean flow, and how the reviewer works in it |
| `agents/conductor.md` | The conductor as the main session: `claude --agent conductor` |
| `agents/*.md` | 12 specialists: scout, planner, test-author, builder, tester, reviewer, auditor, debugger, docs-keeper, data-finder, scribe, assessor. Two general ones, specialist-reader and specialist-writer, are for agents the conductor designs |
| `hooks/orchestra_guard.py` | The guard hook (PreToolUse, PostToolUse, PostToolUseFailure, SubagentStart, SubagentStop) |
| `hooks/full_tests.py` | Runs the full tests and records the result |
| `guards/` | What each specialist may do: named guards, and which of them each agent has |
| `tests/` | Tests: `python3 -m unittest discover -s tests` |
| `.github/workflows/ci.yml` | CI: guard tests on Python 3.10 and 3.13, manifest and agent checks, eval grader tests |
| `evals/` | Evals for the conductor: fixture projects with hidden acceptance tests, a runner and a grader (see `evals/README.md`) |

## Guard rules

| Rule | How it is enforced |
|---|---|
| No agent runs `git push` / `git merge` (or `git pull`) | denied |
| No agent merges a pull request with `gh pr merge` or `gh api` | denied for the conductor during a run, for specialists always; reading with `gh api` is free |
| Only the conductor stages and commits, and commits only on your OK | denied for specialists; `git commit` by the conductor **asks you**, `git add` doesn't |
| Throwing work away stops for approval: `git reset --hard`, `git clean -f`, `git checkout -- .`, `git restore`, `git branch -D`… | **asks you**; denied for every other agent during a run, specialists always. Not covered: `git stash drop`, `git worktree remove --force`, `rm`, git behind `nice -n 5` or `env -u`, and `git checkout` of a file named with `git -C` or a variable |
| Nobody writes the record of the full test run (`.claude/orchestra/tests.json`) | denied during a run; only `full_tests.py` writes it |
| Opening a pull request with `gh pr create` | **asks you**; denied for every other agent during a run, specialists always |
| No agent deploys or publishes (`kubectl apply`, `terraform apply`, `docker push`, `npm publish`…) | denied for every other agent during a run, specialists always; the conductor isn't checked |
| Only `tester` and the conductor run tests, one at a time | denied for other roles; a lock in `.claude/orchestra/test.lock` |
| Nobody edits a real `vendor/` directory | denied (a symlinked `vendor` is not a real one) |
| Only the conductor writes sensitive files: `CLAUDE.md`, dependency and migration files, `.claude/orchestra*`, `.claude/settings*.json`, `.git/` | denied for every other agent during a run, specialists always |
| Migrations, dependency changes, destructive suites stop for approval | **asks you**, also when a shell command (`sed -i`, `>`, `mv`, `rm`…) writes the file |
| A command that needs your approval runs on its own | denied if the same command also writes files: in `bypassPermissions` mode that can skip the approval |
| Writes outside a role's scope | denied |
| Each builder writes only its own owner label's paths | denied; the first builder to write a label's path claims it (`.claude/orchestra/claims.json`), and a new builder can take over the label of one that stopped |
| An agent the conductor stopped is gone for good (`.claude/orchestra/stopped.txt`) | during a run: messages to it are refused and its commands and edits denied; its files and test lock are released for a new agent |
| Agents that aren't orchestra's are read-only during a run, unless the conductor registered them | writes and tests denied; a start with a mistake in the registration is denied with the reason |
| Only the conductor starts orchestra's agents and registered ones | denied for every other agent during a run |
| An agent whose score is under the bar gets no more messages | denied during a run: the conductor starts a new agent instead |
| The conductor changes `.claude/orchestra.json` or the log only on your OK | **asks you** |
| Every report ends with a deciding check | the report is sent back once if `Deciding check:` is missing (SubagentStop, or SubagentHandback in auto mode) |

**Guard files.** What a specialist may do is a set of named guards, in `guards/<name>.json`. Which guards
each agent has is in `guards/presets/agents.json`; every agent also has `core`.

| Guard | What it does |
|---|---|
| `core` | No deploying, and no changes to git, sensitive files or dependencies; the report needs a deciding check |
| `read-only` | No writes, and SELECT queries only |
| `scoped-writer` | May write to its `paths`; with `owned`, also to the paths of the owner label it holds |
| `select-only` | SELECT queries only, for an agent that also writes files or runs tests |
| `test-runner` | May run tests, one at a time, and migrations, which still ask you |
| `judge` | For the assessor: its report must name the agent, the fault and the weight of a mistake |

An agent may write, run tests or run migrations only if one of its guards `grants` it, and a guard's
`checks` win over what another grants. A new guard built from these needs no change to the hook. If a
guard file has a mistake, every specialist is denied until it is fixed. Pushing, merging and editing
`vendor/` are denied by the hook itself, whatever the files say.

**Handed-over commands.** The guard also checks a command that is given to something else to run, with
the same rules as one typed directly: `bash -c '…'`, `bash <<< '…'`, `eval '…'`, `su -c '…'`,
`ssh host …`, `… | xargs <command>`, and text from `echo` or `printf` that a shell runs
(`echo '…' | bash`, `bash <(echo '…')`). A command nested too deep to check is denied.

**Containers.** A command given to `docker` or `podman` with `exec`, `run`, `compose exec` or `compose run` is checked
like one typed directly, also inside `sh -c '…'`: `docker compose exec app composer require x` asks you. An image or
service named after a tool (`docker compose run composer update`) counts as that tool. A path in a container isn't a
project path, and the guard can't tell where the project is mounted. So specialists may write no files in a container.
For the conductor, a path counts as every project file it could be: writing `/app/composer.json` asks you.

**Dependencies.** Composer, npm, pnpm, yarn, bun, pip, uv, poetry and cargo are covered: the commands
that add, update or remove packages, and their manifest and lock files. Installing exactly what is
locked (`npm ci`, `pnpm install --frozen-lockfile`, `poetry install`) and dry runs don't ask;
`pip install -r` does, because requirements are often not pinned. (`composer install` always asks.)
Manifests such as `package.json` and `pyproject.toml` ask whatever the change, also for scripts or
tool settings.

**Deploying.** Covered are changes made with kubectl, helm, terraform, pulumi, ansible, docker, the cloud
and hosting tools (aws, gcloud, az, vercel, fly…), copies to another machine (`scp`, `rsync`), scripts and tasks
named `deploy…`, and publishing packages or GitHub releases. Looking (`kubectl get`, `terraform plan`), local builds
and dry runs are allowed. So is `ssh`, but a command given to it is checked. Change the list with `deploy_commands`.

**Other agents.** During a run, an agent that isn't orchestra's (`Explore`, `general-purpose`, one of your own)
can only read. The conductor can register one in `.claude/orchestra/agents.json` with guards from the table
above, except `owned` and `judge`; it then gets those rules, and `core`. The guard ties a registration to its agent
through a file that Claude Code keeps beside the agent's transcript. If it isn't there, the agent stays
read-only. That also goes for teammates of an agent team, which can't be registered. Only starts made with the
Agent tool are checked.

**New agents.** When none of the 12 fits a task, the conductor may design an agent. It must name what the closest
agent would do badly, a fixed form picks the guards, and you see the design in the plan. The agent runs as
`orchestra:specialist-reader` or `orchestra:specialist-writer`, which can only read until they are registered.

**When the rules apply.** Specialist rules apply whenever an `orchestra:*` agent runs.
Conductor rules, and rules for other subagents, apply only while
`.claude/orchestra/run.json` exists. The conductor creates that file when a run starts and
deletes it when the run ends. In any other session the plugin does nothing.

**Limits.** Edit, Write and NotebookEdit calls are checked exactly. Bash commands are checked
by parsing the command text. That catches redirects, `tee`, `cp`/`mv`/`rm`/`touch`/`mkdir`, `sed -i`,
`curl -o`, `sort -o`, `git diff --output`, `find -delete`, and `tar` or `unzip` extracting files. It does not catch a script that writes files itself, such as `python -c "open(...)"`, or git
commands that change files, such as `git stash pop` or `git switch main`.
Specialists can't write to `/tmp` either; the tester and debugger have `test_files/` for that.
It follows `cd`, and it treats a heredoc given to `cat`, `tee` or `git commit` as text, not as
commands. A heredoc that could be run (`bash <<EOF`, `cat <<EOF | sh`) is still checked line by
line. Commands inside loops, `if` blocks, `{ }` groups, backticks and `"$( )"` are checked too.
It can't see what is inside a script file or a download (`bash setup.sh`, `cat x.sh | bash`,
`curl … | bash`), what `docker cp`, `docker build`, `kubectl exec` or a tool around
containers (`sail`, `ddev`, `lando`) does in or from one, what another language runs (`python3 -c`, `node -e`), or a command after `find -exec`
that isn't a shell.

These aren't caught either:

- **Another program runs the command:** `find -exec rm`, `sudo -u x git push`, `nice -n 5 git push` (an option with a separate value).
- **The command is hidden:** `G=git; $G push`, `git -c alias.p=push p`, `echo $(case $1 in a) git push;; esac)`,
  `$(true) sh <<< 'git push'`, and a quoted `'$('` beside syntax the guard can't follow: `echo $'x' '$(' ; git push; echo ')'`. Also `find . '(' -name a ')' -delete`
  with quoted parentheses; `\(` and `\)` work.
- **Other ways to write a file:** `awk '{ print > "file" }'`, `wget`, `psql -o`, `git archive -o`, and creating an archive (`tar czf`, `zip`).
- **Data changed without a visible SQL write:** `php artisan tinker --execute="User::truncate()"`, and PostgreSQL's
  `SELECT … INTO new_table`.
- **Other ways to merge or push:** `git send-pack`, `git` started by `xargs` with its command from a file or a here-string (`xargs git <<< push`), `curl`,
  `gh pr -R a/b merge`, turning on auto-merge through `gh api`, `gh api` with the whole address in a variable, with `repositories/<id>/…` or a full
  GitHub Enterprise address, and GraphQL read from a file or a variable, called as `/graphql` or a full URL, or with `mergeBranch`.
- **Files a command doesn't name:** the conductor isn't asked when `tar xf a.tar` or `find . -name composer.json -delete`
  touches a dependency or migration file.

Some harmless commands are denied: `docker compose run pytest tests/deploy_test.py`, because the test looks like a deploy script, and
a heredoc for Python, Node, PHP or Ruby with a `>` in it, such as `def f() -> int:`, because it looks like writing to a file. Put such code in a file.

The test lock is released when the command ends, whether it passes or fails
(PostToolUse and PostToolUseFailure). Background test commands release it as soon as they start. When agent teams are on, a
teammate is recognised by its `agent_type`. A session started with `--agent conductor` is the
conductor; a subagent spawned as `orchestra:conductor` is not. You can also name the role with the
`ORCHESTRA_ROLE` environment variable.

## Full test run

Whoever writes the code shouldn't be the one who says it works. `python3 hooks/full_tests.py` runs the project's whole test
suite as one command and records the result, with a hash of the code it tested. The command is `full_test_command` in
`.claude/orchestra.json`; there is no other way to pass one, so nobody can run fewer tests and call it the full run.

In a run whose `run.json` says `"workflow": "lean"`, the question at `git commit` starts with what the record says:

- `Tests: green on exactly this code`
- `Tests: RED, 2 failed`
- `Tests: not run on this code`, when a file or the command changed since then

It also says how many changed files are not in the commit. It never stops you from committing red code.

The script also writes the change it tested to `.claude/orchestra/review.diff`, for the reviewer: everything since the branch left the main
branch, new files included. On the main branch that is everything since `origin`'s last known state, or since the last commit if there is no
`origin`. If git can't tell where the branch left the main branch (a shallow clone, or a main branch with another name than `main` or `master`),
it holds only what isn't committed yet, and the script says so. It has git ignore `.claude/orchestra/`, through `.git/info/exclude`.

The hash covers tracked and new files. It leaves out files that git ignores, such as `.env` or installed packages, changes inside
submodules, `.claude/orchestra/` and `.claude/plans/`. The guard can't catch a script file that writes the record itself, a record written while no run is open, or
an unusual command that writes it: `dd of=`, `cp -t`, `tar -C`, `python3 -c` from inside that folder, or Python
code piped in from another command.

## Spawn log

During a run the hook records every agent in `.claude/orchestra/log.jsonl`, one event per line,
joined by `agent_id`:

| Event | When | Fields besides `time`, `agent_id` and `role` |
|---|---|---|
| `start` | the agent starts | `ticket`, `workflow`, `mode`, `run` (when the run started) |
| `deny` | the guard denies one of its calls | `tool` |
| `stop` | its report is accepted | `model`, `effort`, `tokens`, `result`, `deciding_check`; of an assessor also `assessment` |

Print a table per role, model and effort, from the project folder:

```bash
python3 <path to the plugin>/hooks/orchestra_guard.py --log-summary
```

`tokens` is the total of the agent's own transcript. An agent that was sent back to work has more
than one `stop`; the last one holds its whole total. `no stop` means the agent was killed or is
still running. Registered agents show with their role, and other agents as `other:<type>`. The log holds no
prompts, code, commands or paths, it stays after the run ends, and it isn't committed. Delete the
file to start over. If it can't be written, the guard's decisions stay the same.

## Agent score

When a check fails, the reviewer finds a blocking problem or you say that something is wrong, the `assessor`
judges that mistake: whose fault it is, and how bad it is from 1 to 100. An agent starts at 100 and loses the
weight of its own mistakes; a fault in the brief or the plan costs it nothing. Under the bar, 75, or after
a second mistake on the same step, the conductor replaces it with a new agent that knows what went wrong. If that
one makes a mistake on the step too, the conductor stops and asks you. The guard takes the weights from
the assessor's own reports. To see the scores of a run, from the project folder:

```bash
python3 <path to the plugin>/hooks/orchestra_guard.py --scores
```

Set another bar with `"score_bar": 60` in `.claude/orchestra.json`: 100 replaces an agent after any
mistake, and 0 only after a second one on the same step.

## Model and effort

Each agent has a normal model and effort, set in its file, from Sonnet at low effort for searching to Opus at high
effort for debugging. The conductor picks another row of its table when the task needs it, and starts a
replacement one row up. The effort in the file wins over the one you picked with `/effort`. To set one effort for
everything, use the environment variable `CLAUDE_CODE_EFFORT_LEVEL`. A different effort for one start needs Claude Code 2.1.292,
or 2.1.329 in an agent team. Teammates in split panes may not get the effort in the file.

At the start of a run the conductor looks at the score of each setup (role, model and effort): the average
score of its agents over its last 20 runs. Under the bar after at least 10 runs, it uses a stronger setup from then on
and tells you. To see the table, from the project folder:

```bash
python3 <path to the plugin>/hooks/orchestra_guard.py --setups
```

It reads the spawn log, so deleting the log starts the scores over. Runs from before 2.1 don't count.

## Per-project overrides: `.claude/orchestra.json`

Each list key replaces the default. An `extra_<key>` key adds to the default instead.

Paths in `approval_paths`, `migration_paths` and `conductor_only_paths` are conductor-only:
every other agent is denied, and the conductor asks you first for approval and migration paths.
Files under `tests/` and `docs/` are not treated as migrations.

```json
{
  "scopes": { "test-author": ["tests/**", "server/tests/**"], "builder": [] },
  "score_bar": 75,
  "full_test_command": "vendor/bin/phpunit",
  "extra_test_patterns": ["^\\./bin/run-at\\b"],
  "extra_migration_paths": ["server/app/db/migrations/**"],
  "extra_approval_paths": ["go.mod", "go.sum"],
  "extra_dependency_commands": ["^go\\s+(get|mod\\s+tidy)\\b"],
  "extra_deploy_commands": ["^\\./bin/ship\\b"],
  "extra_conductor_only_paths": [".env"],
  "extra_destructive_patterns": ["\\bmake\\s+reset-db\\b"],
  "migration_commands": ["\\balembic\\s+upgrade\\b"],
  "composer_commands": ["^composer\\s+(require|update|remove)\\b"]
}
```

## Does it help?

Not shown yet. In a first comparison on two small test projects, plain Claude Code passed as often as the plugin, and the
plugin cost 3 to 6 times as much. That was one trial each, so it doesn't settle the question. See [evals/RESULTS.md](evals/RESULTS.md).

## Versioning

`version` in `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` is the
release number; keep the two equal. While 3.0 is being built they differ: `main` holds 3.0, and the marketplace
entry points at the tag of the stable release, so an install or update gives 2.1.0. Claude Code caches each installed plugin by that
number, so users only get a change once it ships with a bump.

- **Patch** (1.5.x): fixes that change no behaviour a user relies on.
- **Minor** (1.x.0): new agents, skills, workflows or options.
- **Major** (x.0.0): breaking changes: a renamed or removed agent or skill, a new
  `run.json` or `.claude/orchestra-owners` format, or a guard rule that now denies
  what it allowed. Closing a way around an existing rule is a fix, not a breaking change.

Bump the version in the PR that makes the change. After the merge, a workflow
(`.github/workflows/release.yml`) tags the merge commit on `main` and publishes a release.

Work goes straight to `main` through PRs. For a risky change, ship a prerelease
version (`1.6.0-rc.1`) first.

`main` is the only branch until the next major version starts. Then branch
`release/<major>` from the last tag of the current one (for example
`git switch -c release/1 v1.9.0`) and keep fixes for that line there.

### Upgrading from 1.x to 2.0

During a run, agents that aren't orchestra's could write files and end without a deciding check. Now they
can only read, unless the conductor registers them, and a report without a deciding check is sent back once.
They can't start orchestra's agents any more; only the conductor can. Teammates of an agent team that aren't
orchestra's can't be registered, so they stay read-only.
Nothing changes outside a run, for orchestra's own agents, or in `.claude/orchestra.json`. Finish an open run
before you upgrade.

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
