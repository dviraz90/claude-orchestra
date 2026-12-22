# Plan: finish the single command

Status on 2026-12-22. Work through the steps in order and tick them off.

## Where things stand

| PR | What | State |
|---|---|---|
| #1–#5 | Eval harness, scope rules, guard parsing, commands inside blocks | merged into `main` |
| [#6](https://github.com/dviraz90/claude-orchestra/pull/6) | A command that needs approval runs on its own (v1.2.3) | open, CI green |
| [#7](https://github.com/dviraz90/claude-orchestra/pull/7) | `/orchestra:conductor <ticket>` runs the whole ticket (v1.3.0) | open, based on #6 |

Tested so far for #7: dry runs of 8 ticket states, each choosing the right first step.
**Not tested:** a real ticket from start to finish with the single command.

## Rules

- Merge, and spend money on trials, only with the owner's OK.
- Never change a fixture or its hidden tests to make a trial pass.
- One PR per fix, with tests. Bump the version in `plugin.json` and `marketplace.json` together.

## Setup

Needs Python 3.10+, git, PHP 8.1+, Composer and the `claude` CLI, signed in.

```bash
git clone https://github.com/dviraz90/claude-orchestra
cd claude-orchestra
git checkout feat/single-command
python3 -m unittest discover -s tests
```

## Step 1: test the single command

- [ ] **Let the harness take a prompt.** It always runs `/orchestra:conductor deliver 1001` from
      `fixture.json`. Add a `--prompt` option to `evals/orchestra_eval.py run`, with a test and a
      line in `evals/README.md`. Don't edit the fixture.
- [ ] **Run 3 trials up to the commit approval** (about $2 each):
      ```bash
      python3 evals/orchestra_eval.py run --trials 3 --max-budget-usd 5 --keep \
        --prompt "/orchestra:conductor 1001" --label single-command
      ```
      Done when all 3 pass all five checks and stop to ask for the commit OK.
- [ ] **Do one run past the commit, by hand.** A headless run can't do this: with nobody to
      answer the guard's question, Claude Code refuses the commit. Copy
      `evals/fixtures/discount-codes/repo` to an empty folder, run `git init`, commit everything,
      run `composer install`, then start
      `claude --plugin-dir <this repo>` there and type `/orchestra:conductor 1001`.
      Done when, after your commit OK, it runs `ready` and then `close` without being called again.

## Step 2: merge

- [ ] Merge #6 into `main`.
- [ ] Point #7 at `main`, wait for green CI, then merge it.
- [ ] Check that CI on `main` is green.
- [ ] Update the installed plugin and start a new session.

## Step 3: known gaps, most important first

- [ ] **Shell edits skip an approval.** If the conductor changes `composer.json` or a migration
      file through Bash (`sed -i composer.json`), nobody is asked. Edit and Write do ask.
      Fix in `check_bash` in `hooks/orchestra_guard.py`.
- [ ] **Replacing a builder.** The new builder is blocked, because the old one still holds the
      files in `.claude/orchestra/claims.json`. `SKILL.md` says to delete the label first, but the
      conductor sometimes forgets.
- [ ] **Block counts are too high.** The harness also counts the conductor reading the guard's
      source as a guard denial (7 reported, 2 real, in the last 3 trials).
- [ ] **Dependencies: Composer only.** npm, pip and cargo changes don't ask for approval.
- [ ] **Mode choice.** No rule covers a plan with more than 3 tasks whose batches can't run in
      parallel.
- [ ] **Missing fixtures.** None covers a plan that breaks a style rule in `CLAUDE.md`, a bugfix,
      or a ticket with no plan yet.
- [ ] **Quoted scripts.** The guard doesn't look inside `bash -c '…'`. No recorded run used it, so
      this can wait.
