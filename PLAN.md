# Plan: finish the single command

Status on 2026-12-22, `main` at v1.4.2. Work through the steps in order and tick them off.

## Where things stand

| PR | What | State |
|---|---|---|
| #1–#5 | Eval harness, scope rules, guard parsing, commands inside blocks | merged into `main` |
| [#6](https://github.com/dviraz90/claude-orchestra/pull/6) | A command that needs approval runs on its own (v1.2.3) | merged into `main` |
| [#7](https://github.com/dviraz90/claude-orchestra/pull/7) | `/orchestra:conductor <ticket>` runs the whole ticket (v1.3.0) | merged into `main` |
| [#8](https://github.com/dviraz90/claude-orchestra/pull/8) | `claude --agent conductor` starts a session as the conductor (v1.4.0) | merged into `main` |
| [#9](https://github.com/dviraz90/claude-orchestra/pull/9) | Shell edits to composer and migration files ask (v1.4.1) | merged into `main` |
| [#10](https://github.com/dviraz90/claude-orchestra/pull/10) | MIT licence | merged into `main` |
| [#11](https://github.com/dviraz90/claude-orchestra/pull/11) | Quoted scripts such as `bash -c` are checked (v1.4.2) | merged into `main` |

Tested: dry runs of 8 ticket states, and 3 trials up to the commit approval.
**Not tested:** a real ticket past the commit, through `ready` and `close`.

## Rules

- Merge, and spend money on trials, only with the owner's OK.
- Never change a fixture or its hidden tests to make a trial pass.
- One PR per fix, with tests. Bump the version in `plugin.json` and `marketplace.json` together.

## Setup

Needs Python 3.10+, git, PHP 8.1+, Composer and the `claude` CLI, signed in.

```bash
git clone https://github.com/dviraz90/claude-orchestra
cd claude-orchestra
python3 -m unittest discover -s tests
```

## Step 1: test the single command

- [x] **Let the harness take a prompt.** It always runs `/orchestra:conductor deliver 1001` from
      `fixture.json`. Add a `--prompt` option to `evals/orchestra_eval.py run`, with a test and a
      line in `evals/README.md`. Don't edit the fixture.
- [x] **Run 3 trials up to the commit approval** (about $2 each):
      ```bash
      python3 evals/orchestra_eval.py run --trials 3 --max-budget-usd 5 --keep \
        --prompt "/orchestra:conductor 1001" --label single-command
      ```
      Done when all 3 pass all five checks and stop to ask for the commit OK.
      Result (from #8): 3 of 3, mean cost $1.40.
- [ ] **Do one run past the commit, by hand.** A headless run can't do this: with nobody to
      answer the guard's question, Claude Code refuses the commit. Copy
      `evals/fixtures/discount-codes/repo` to an empty folder, run `git init`, commit everything,
      run `composer install`, then start
      `claude --plugin-dir <this repo>` there and type `/orchestra:conductor 1001`.
      Done when, after your commit OK, it runs `ready` and then `close` without being called again.

## Step 2: merge

- [x] Merge #6 into `main`.
- [x] Point #7 at `main`, wait for green CI, then merge it.
- [x] Check that CI on `main` is green.
- [ ] Update the installed plugin and start a new session.

## Step 3: known gaps, most important first

- [x] **Shell edits skip an approval.** If the conductor changes `composer.json` or a migration
      file through Bash (`sed -i composer.json`), nobody is asked. Edit and Write do ask.
      Fixed in v1.4.1: shell writes the guard recognises ask too. A script that writes the file
      itself (`python3 -c …`), or git (`git restore composer.json`), still isn't seen.
- [ ] **Replacing a builder.** The new builder is blocked, because the old one still holds the
      files in `.claude/orchestra/claims.json`. `SKILL.md` says to delete the label first, but the
      conductor sometimes forgets.
- [ ] **Block counts are too high.** The harness also counts the conductor reading the guard's
      source as a guard denial (7 reported, 2 real, in the last 3 trials).
- [x] **Dependencies: Composer only.** npm, pip and cargo changes didn't ask for approval.
      Fixed in v1.5.0, also for pnpm, yarn, bun, uv and poetry.
- [ ] **Mode choice.** No rule covers a plan with more than 3 tasks whose batches can't run in
      parallel.
- [ ] **Missing fixtures.** None covers a plan that breaks a style rule in `CLAUDE.md`, a bugfix,
      or a ticket with no plan yet.
- [x] **Quoted scripts.** The guard didn't look inside `bash -c '…'`.
      Fixed in v1.4.2: scripts in `bash -c`, `bash <<<` and `eval` follow the same rules as typed
      commands, and so does a command continued on the next line with `\`.
- [ ] **Other ways to run a hidden command.** Still not seen: `echo 'git push' | bash`,
      `bash <(…)`, `xargs git push`, `su -c`, `ssh`, `python3 -c`, and scripts nested more than 5
      deep when the conductor runs them.
