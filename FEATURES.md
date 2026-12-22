# Features — claude-orchestra

Source: `PLAN.md` · Generated: 2026-12-22, `main` at v1.4.2

`PLAN.md` has no step IDs, so `[3.4]` means step 3, item 4, counted from the top.

## Index

| ID | Feature | Depends on | Size | Status |
|---|---|---|---|---|
| F01 | Live check of the whole ticket (owner) | — | S | todo |
| F02 | Approval for npm, pip and cargo changes | — | M | todo |
| F03 | Replacing a builder without manual cleanup | — | S | todo |
| F04 | Accurate guard-denial counts in the evals | — | S | todo |
| F05 | Mode rule for longer plans that run in sequence | — | S | todo |
| F06 | Eval fixture: plan against a style rule | — | M | todo |
| F07 | Eval harness: grade a run that should stop at an early gate | — | M | todo |
| F08 | Eval fixture: bugfix | F07 | M | todo |
| F09 | Eval fixture: ticket with no plan | F07 | S | todo |
| F10 | More hidden-command forms in the guard | — | M | todo |

F01 is the owner's and can happen at any time. The rest are in suggested build order: missing
approvals first, then what blocks a run, then measurement.

## Dependency graph

```mermaid
graph TD
  F07[F07 grade early gates] --> F08[F08 bugfix fixture]
  F07 --> F09[F09 no-plan fixture]
```

F01–F06 and F10 don't depend on anything. F02, F03 and F10 all edit `hooks/orchestra_guard.py`, and
every plugin change bumps the version, so do those one after another to avoid conflicts.

## Done criteria for every feature

- [ ] New tests fail before the change and pass after it; `python3 -m unittest discover -s tests` passes
- [ ] `claude plugin validate .` passes and CI is green on Python 3.10 and 3.13
- [ ] One PR into `main`; a change to the plugin itself bumps `plugin.json` and `marketplace.json` together
- [ ] Item ticked in `PLAN.md`, status updated here
- [ ] No existing fixture or hidden test changed to make a trial pass
- [ ] Merging and paid trials only with the owner's OK

---

## F01 — Live check of the whole ticket (owner)

**Goal:** `/orchestra:conductor <ticket>` is proven from start to `close`, on the current guard.
**Depends on:** —
**Modules / areas:** none; run by hand
**Rules that apply:** money and merges need the owner's OK
**Size:** S

### Tasks
- [ ] [2.4] Update the installed plugin and start a new session
- [ ] [1.3a] Copy `evals/fixtures/discount-codes/repo` to an empty folder, `git init`, commit everything, `composer install`
- [ ] [1.3b] Start `claude --plugin-dir <this repo>` there and type `/orchestra:conductor 1001`
- [ ] [1.3c] Give the commit OK when asked, and note anything that blocks or asks wrongly

### Acceptance criteria
- [ ] After the commit OK it runs `ready` and then `close` without being called again
- [ ] The guard blocks nothing the conductor was right to do

---

## F02 — Approval for npm, pip and cargo changes

**Goal:** during a run, dependency changes ask the user whatever the package manager, as Composer does.
**Depends on:** —
**Modules / areas:** `hooks/orchestra_guard.py`, `tests/test_guard.py`, README, `SKILL.md`
**Rules that apply:** only the conductor changes dependencies; an approval runs on its own
**Size:** M

### Tasks
- [ ] [3.4a] Ask before npm, pip and cargo commands that change dependencies
- [ ] [3.4b] Ask before writes to their manifest and lock files, through Edit, Write and Bash
- [ ] [3.4c] Deny both for every other agent
- [ ] [3.4d] Document the new defaults and how a project overrides them in `.claude/orchestra.json`

### Acceptance criteria
- [ ] `npm install x`, `pip install x`, `cargo add x` and `sed -i … package.json` ask the conductor, also inside `bash -c`
- [ ] The same commands and writes are denied for a builder, even when an owner line matches
- [ ] Reading commands (`npm ls`, `pip list`, `cargo tree`) and test commands (`npm test`, `cargo test`) don't ask
- [ ] Existing `approval_paths` and `composer_commands` settings keep working

---

## F03 — Replacing a builder without manual cleanup

**Goal:** when the conductor replaces a builder, the new one can write its files at once.
**Depends on:** —
**Modules / areas:** `hooks/orchestra_guard.py` (builder claims), `tests/test_guard.py`, `SKILL.md`
**Rules that apply:** each builder writes only its own label's paths
**Size:** S

### Tasks
- [ ] [3.2a] Make handing over a label reliable instead of relying on the conductor to edit `claims.json`
- [ ] [3.2b] Update the "replace a builder" instruction in `SKILL.md`

### Acceptance criteria
- [ ] A replacement builder can write the label's paths without anyone deleting the claim by hand
- [ ] Two builders working at the same time still can't write the same label's paths
- [ ] A builder sent back to fix review findings can still write its own paths

---

## F04 — Accurate guard-denial counts in the evals

**Goal:** `guard_denials` counts only calls the guard really denied.
**Depends on:** —
**Modules / areas:** `evals/orchestra_eval.py` (`transcript_metrics`), `tests/test_evals.py`, `evals/README.md`
**Rules that apply:** never change a fixture to make a trial pass
**Size:** S

### Tasks
- [ ] [3.3a] Count real denials instead of any tool result that contains `orchestra guard:`
- [ ] [3.3b] Test with a transcript that has both a real denial and a read of the guard's source

### Acceptance criteria
- [ ] Reading or searching `orchestra_guard.py` adds nothing to the count
- [ ] Real denials are still counted, for the conductor and for subagents

---

## F05 — Mode rule for longer plans that run in sequence

**Goal:** the conductor has a clear mode for a plan with more than 3 tasks whose batches can't run in parallel.
**Depends on:** —
**Modules / areas:** `skills/conductor/SKILL.md` (*Step 0*, item 3), `tests/test_plugin.py`
**Rules that apply:** independent review stays
**Size:** S

### Tasks
- [ ] [3.5a] Add the missing rule next to Lite mode and Team mode
- [ ] [3.5b] Check `references/workflows.md` and `references/briefs.md` agree with it

### Acceptance criteria
- [ ] Every combination of task count, file count and parallel or not leads to exactly one mode
- [ ] A dry run on a plan with more than 3 sequential tasks picks the new mode (costs money: owner's OK)

---

## F06 — Eval fixture: plan against a style rule

**Goal:** the evals show whether an approved plan's explicit choice stands over a style rule in `CLAUDE.md`.
**Depends on:** —
**Modules / areas:** `evals/fixtures/<new>/`, `tests/test_evals.py`, `evals/README.md`
**Rules that apply:** `discount-codes` stays as it is
**Size:** M

### Tasks
- [ ] [3.6a] New fixture: `repo/` with an approved plan that breaks a style rule, `hidden/`, `reference/`, `fixture.json`
- [ ] [3.6b] Cover it in `tests/test_evals.py` like `discount-codes`

### Acceptance criteria
- [ ] The untouched project fails the hidden tests and the reference solution passes them
- [ ] A solution that follows the style rule instead of the plan fails
- [ ] 3 trials run and their results are reported in chat, not committed (costs money: owner's OK)

---

## F07 — Eval harness: grade a run that should stop at an early gate

**Goal:** a fixture can say that the right outcome is to stop and ask before any code is written.
**Depends on:** —
**Modules / areas:** `evals/orchestra_eval.py` (`grade`), `tests/test_evals.py`, `evals/README.md`
**Rules that apply:** grading of `discount-codes` doesn't change
**Size:** M

Needed because a trial passes only when the hidden tests pass. A bugfix run stops for the choice
of fix and a ticket with no plan stops for plan approval, both before there is a solution.

### Tasks
- [ ] [3.6c] Let `fixture.json` name the gate where the run should stop; the default stays the commit OK
- [ ] [3.6d] Grade such a run on that stop, on what it produced and on having changed no source file
- [ ] [3.6e] Test it with the fake `claude` runner

### Acceptance criteria
- [ ] A run that stops at the named gate passes; one that carries on past it fails
- [ ] Reports for `discount-codes` are the same as before

---

## F08 — Eval fixture: bugfix

**Goal:** the evals cover the `bugfix` workflow up to the choice of fix.
**Depends on:** F07
**Modules / areas:** `evals/fixtures/<new>/`, `tests/test_evals.py`, `evals/README.md`
**Rules that apply:** as F06
**Size:** M

### Tasks
- [ ] [3.6f] New fixture: a project with a known bug and a ticket that reports it
- [ ] [3.6g] Check that the confirmed cause it presents is the real one

### Acceptance criteria
- [ ] A run that names the real cause and stops for the choice of fix passes
- [ ] A run that names a wrong cause, or fixes without asking, fails
- [ ] 3 trials run and their results are reported in chat, not committed (costs money: owner's OK)

---

## F09 — Eval fixture: ticket with no plan

**Goal:** the evals cover a ticket that starts at `plan`.
**Depends on:** F07
**Modules / areas:** `evals/fixtures/<new>/`, `tests/test_evals.py`, `evals/README.md`
**Rules that apply:** as F06
**Size:** S

### Tasks
- [ ] [3.6h] New fixture: a project and a ticket text, with no plan file
- [ ] [3.6i] Check the drafted plan: right place, marked as a draft, covers the ticket

### Acceptance criteria
- [ ] A run that drafts a plan and stops for approval passes
- [ ] A run that writes code or marks the plan approved itself fails
- [ ] 3 trials run and their results are reported in chat, not committed (costs money: owner's OK)

---

## F10 — More hidden-command forms in the guard

**Goal:** the guard sees the remaining plain ways of handing a command to something else to run.
**Depends on:** —
**Modules / areas:** `hooks/orchestra_guard.py` (`segments`, `shell_script`), `tests/test_guard.py`, README
**Rules that apply:** all guard rules, for every role
**Size:** M

### Tasks
- [ ] [3.8a] Check text piped to a shell: `echo 'git push' | bash`, `bash <(…)`
- [ ] [3.8b] Check the command after `xargs`, `su -c` and `ssh`
- [ ] [3.8c] Never let the conductor run a script nested too deep to check
- [ ] [3.8d] Decide on `python3 -c` (see *Open questions*)

### Acceptance criteria
- [ ] Each form with `git push` is denied, for the conductor and for specialists
- [ ] Harmless uses (`echo x | grep y`, `ls | xargs wc -l`) are still allowed
- [ ] The README says which forms the guard can't see

---

## Coverage check

| Plan step | Feature |
|---|---|
| 1.1, 1.2 | done (#8) |
| 1.3 | F01 |
| 2.1, 2.2, 2.3 | done |
| 2.4 | F01 |
| 3.1 Shell edits skip an approval | done (#9) |
| 3.2 Replacing a builder | F03 |
| 3.3 Block counts are too high | F04 |
| 3.4 Dependencies: Composer only | F02 |
| 3.5 Mode choice | F05 |
| 3.6 Missing fixtures | F06, F07, F08, F09 |
| 3.7 Quoted scripts | done (#11) |
| 3.8 Other ways to run a hidden command | F10 |

F07 isn't named in the plan; it is split out of 3.6 because F08 and F09 can't be graded without it.

## Open questions

1. **F02:** should an install that only restores what is locked (`npm ci`, `pip install -r requirements.txt`)
   ask? Suggested: `npm ci` doesn't; `pip install -r` does, as requirements are often not pinned.
2. **F02:** the plan names npm, pip and cargo. Include pnpm, yarn, bun, uv and poetry? Suggested: yes, same patterns.
3. **F05:** which mode? Suggested: one builder at a time in plan order, with tester and reviewer as in team mode.
4. **F10:** `python3 -c` can't be checked reliably. Suggested: say so in the README and leave it.
