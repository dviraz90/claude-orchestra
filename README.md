# orchestra: conductor plugin for Claude Code

This plugin implements the *Conductor operation schema*. The main session acts as the
**conductor**. It plans, briefs the specialists, checks their work by re-running each
report's deciding check, and is the only one that talks to you. Specialists message each
other directly (agent teams) so the work does not wait on the conductor.

## Install (once per machine, then it works in every project)

```bash
claude plugin marketplace add dviraz90/claude-orchestra   # or a local path to this folder
claude plugin install orchestra@orchestra --scope user
```

Optional: turn on agent teams so specialists can message each other directly. In
`~/.claude/settings.json`:

```json
{ "env": { "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1" } }
```

Without teams, the conductor uses ordinary subagents and passes the handovers along itself.

## Use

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
/orchestra:conductor deliver 1234          # mode picked automatically: lite or team
/orchestra:conductor bugfix 1240 --lite
/orchestra:conductor ready 1234
/orchestra:conductor close 1234
/orchestra:conductor feedback 1234
```

The plan lives in `.claude/plans/feature_<ticket>.md`. File ownership for builders is in
`.claude/orchestra-owners`. Run state is in `.claude/orchestra/` (the conductor excludes this
folder from git locally).

## What's inside

| Path | What |
|---|---|
| `skills/conductor/` | The conductor: modes, gates, roster, workflows, brief/report formats |
| `agents/*.md` | 11 specialists: scout, planner, test-author, builder, tester, reviewer, auditor, debugger, docs-keeper, data-finder, scribe |
| `hooks/orchestra_guard.py` | The guard hook (PreToolUse, PostToolUse, PostToolUseFailure, SubagentStop) |
| `tests/test_guard.py` | Tests for the guard: `python3 -m unittest discover -s tests` |
| `.github/workflows/ci.yml` | CI: guard tests on Python 3.10 and 3.13, manifest and agent checks, eval grader tests |
| `evals/` | Evals for the conductor: fixture projects with hidden acceptance tests, a runner and a grader (see `evals/README.md`) |

## Guard rules

| Rule | How it is enforced |
|---|---|
| No agent runs `git push` / `git merge` (or `git pull`) | denied |
| Only the conductor stages and commits, only on your OK | denied for specialists; `git add`/`git commit` by the conductor **asks you** |
| Only `tester` and the conductor run tests, one at a time | denied for other roles; a lock in `.claude/orchestra/test.lock` |
| Nobody edits a real `vendor/` directory | denied (a symlinked `vendor` is not a real one) |
| Only the conductor edits `CLAUDE.md` | denied for specialists |
| Migrations, composer changes, destructive suites stop for approval | **asks you** |
| A command that needs your approval runs on its own | denied if the same command also writes files: in `bypassPermissions` mode that can skip the approval |
| Writes outside a role's scope | denied |
| Each builder writes only its own owner label's paths | denied; the first builder to write a label's path claims it (`.claude/orchestra/claims.json`) |
| Every report ends with a deciding check | SubagentStop sends the report back once if `Deciding check:` is missing |

**When the rules apply.** Specialist rules apply whenever an `orchestra:*` agent runs.
Conductor rules, and rules for other subagents, apply only while
`.claude/orchestra/run.json` exists. The conductor creates that file when a run starts and
deletes it when the run ends. In any other session the plugin does nothing.

**Limits.** Edit, Write and NotebookEdit calls are checked exactly. Bash commands are checked
by parsing the command text. That catches redirects, `tee`, `cp`/`mv`/`rm`/`touch`/`mkdir` and
`sed -i`. It does not catch a script that writes files itself, such as `python -c "open(...)"`.
It follows `cd`, and it treats a heredoc given to `cat`, `tee` or `git commit` as text, not as
commands. A heredoc that could be run (`bash <<EOF`, `cat <<EOF | sh`) is still checked line by
line. Commands inside loops, `if` blocks, `{ }` groups, backticks and `"$( )"` are checked too.
It does not look inside a quoted script, such as `bash -c 'git push'`.
The test lock is released when the command ends, whether it passes or fails
(PostToolUse and PostToolUseFailure). Background test commands release it as soon as they start. When agent teams are on, a
teammate is recognised by its `agent_type`. You can also name the role with the
`ORCHESTRA_ROLE` environment variable.

## Per-project overrides: `.claude/orchestra.json`

Each list key replaces the default. An `extra_<key>` key adds to the default instead.

```json
{
  "scopes": { "test-author": ["tests/**", "server/tests/**"], "builder": [] },
  "extra_test_patterns": ["^\\./bin/run-at\\b"],
  "extra_migration_paths": ["server/app/db/migrations/**"],
  "extra_approval_paths": ["package.json"],
  "extra_destructive_patterns": ["\\bmake\\s+reset-db\\b"],
  "migration_commands": ["\\balembic\\s+upgrade\\b"],
  "composer_commands": ["^composer\\s+(require|update|remove)\\b"]
}
```
