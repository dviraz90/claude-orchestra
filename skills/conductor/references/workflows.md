# Workflows

`A ⇄ B` is a loop between two roles until B accepts. **[gate]** stops for the
user's word. Every specialist hands back a report that ends with a deciding
check; the conductor re-runs it before the next step.

Called with only a ticket, the conductor goes from one workflow to the next by
itself; see *The whole ticket* in SKILL.md. Called with a workflow, it runs that
one and ends.

## plan

```
scout (sibling check) → planner ⇄ reviewer (plan review loop)
  → conductor verifies in the code → [gate] you approve the plan
```

1. **scout — sibling check.** Find existing code that already does part of the
   ticket, similar features to copy the shape of, and every file the ticket
   touches. Answers with file:line.
2. **planner ⇄ reviewer.** The planner writes `.claude/plans/feature_<ticket>.md`
   (template below) from the ticket and the scout's map. The reviewer reviews
   the plan against the ticket/spec and `CLAUDE.md`. Loop until the reviewer has
   no blockers. Blockers are a mistake of the planner: follow *Mistakes and scores* in `SKILL.md`.
3. **Conductor verifies in the code.** Spot-check every file:line the plan
   relies on, and that each task's files exist (or are new by design).
4. **[gate]** Show the task table, test-first tasks, new agents, risks and open questions.
   The user approves or edits.

### Plan template (`.claude/plans/feature_<ticket>.md`)

```markdown
# <ticket>: <title>
Spec: <link or summary> · Status: draft | approved (<date>)

## Acceptance criteria
- AC1 ...

## Tasks
| ID | Task | Files | Test-first | Check | Depends on | Batch |
|----|------|-------|-----------|-------|------------|-------|
| T1 | ...  | path/a.py, path/b.py | yes: tests/test_x.py::test_y | `pytest tests/test_x.py` → passes | — | A |

## Acceptance tests
- AT1: steps, expected result, auto (script path) or manual

## New agents (only if there are any)
- <role>: closest agent and what it would do badly · guards and paths · its check

## Risks / open questions
```

## deliver (team mode)

The red test is always seen failing before the code exists.

```
conductor: owners file from the plan
  ├─ test-author (if ≥2 test-first tasks) → tester confirms red → hands red to builder
  └─ builders start on their tasks that have no test
builder ⇄ tester (green) → reviewer ⇄ builder (fix loop)
  → data-finder + tester (auto ATs) → docs-keeper → scribe (commit message)
  → [gate] commit OK → conductor commits
```

1. Check the plan is approved. Its explicit choices stand over style and
   convention rules; stop only for the conflicts listed in SKILL.md
   (*Conflicts with an approved plan*), and do that check before the run
   starts. Write `.claude/orchestra-owners` from the task
   table: batches with no shared files go to different builders (one owner
   label each, opus; sonnet for glue tasks). 3 to 5 teammates at a time.
2. **Red first.** `test-author` joins when the plan has **2 or more** test-first
   tasks: it writes all their tests under `tests/`, then the `tester` runs each
   one and confirms it fails for the expected reason (not an import/syntax
   error). The tester hands the confirmed red list to the owning builder.
   With fewer than 2, the builder writes its own test and the tester still
   confirms it red before the builder writes the code.
3. **Build.** Each builder starts on its tasks that have no test while the red
   tests are written, and implements a test-first task only after it holds the
   confirmed red for it. Builder ⇄ tester until green. Builders never run tests.
4. **Review.** `reviewer` reviews the full diff against the plan, the spec and
   `CLAUDE.md`. Blocking findings are a mistake of the owning builder: follow
   *Mistakes and scores* in `SKILL.md`. Fixes stay inside the files in the plan's task table; a fix
   that needs another file is a plan change (see "Stay inside the plan's files"
   in `SKILL.md`). Non-blocking notes go to the final message, not into fixes.
5. **Acceptance.** If the plan has auto ATs: `data-finder` finds existing local
   records for each AT step; `tester` runs the auto ATs one at a time.
6. **Docs.** `docs-keeper` updates the docs the diff affects.
7. **Commit message.** `scribe` drafts it from the diff and the plan.
8. **[gate] commit OK.** First check that every changed file is in the task
   table; if not, stop and report instead. Show the diff stat, the tests run and the message. On
   OK, the conductor stages exactly the files in the diff and commits.

## deliver (sequence mode)

The steps, roles and gates of team mode, except:

- **One builder** (opus) owns all the plan's tasks under one label. It does them in plan
  order and keeps what it learned from one task to the next.
- **One task at a time.** The `tester` confirms a task's tests red just before that task
  is built, since they may need the code of earlier tasks. The builder starts the next
  task once this one is green.
- The `reviewer` reviews the full diff once, after the last task.

## deliver (lite mode)

The conductor implements and runs the tests itself (red first, then green),
then `reviewer` reviews the diff, then **[gate] commit OK**, then the conductor
commits. No other subagent.

## bugfix

```
debugger-1..n (one per candidate cause) → [gate] you pick the fix
  → builder ⇄ tester → reviewer → scribe → docs-keeper → [gate] commit OK
```

1. Reproduce first: one `debugger` reproduces the bug as a failing script or
   test in `test_files/`. Then list the candidate causes and give each one its
   own debugger to **confirm or kill** (none if the reproduction already
   proves the cause).
2. **[gate]** Present the confirmed cause(s) with evidence and fix options; the
   user picks.
3. A regression test is seen red (tester), then `builder ⇄ tester` to green.
   Small fixes may run in lite mode (the conductor fixes, reviewer reviews).
4. `reviewer`, then `scribe` (commit message) and `docs-keeper` (if behaviour
   documented anywhere changed).
5. **[gate] commit OK**, conductor commits.

## ready

```
auditor ┐
reviewer├ in parallel, read-only → conductor: one verdict with numbered blockers
scout   ┘
```

- `auditor`: status (branch, uncommitted work, plan checkboxes, tests last run)
  and scope (every changed file maps to a plan task; nothing missing, nothing extra).
- `reviewer`: the branch diff against the plan, spec and `CLAUDE.md`.
- `scout`: callers and siblings the diff may have missed.

Verdict: **READY** or **NOT READY**, then numbered blockers (each with file:line
and the fix), then non-blocking notes. Nobody writes anything.

## close

```
auditor (status, then scope) → scribe (commit message) → [gate] commit OK
  → scribe (Redmine summary)
```

1. `auditor`: status, then scope. Blockers stop the close.
2. `scribe` drafts the final commit message (if anything is uncommitted).
3. **[gate] commit OK**, conductor commits.
4. `scribe` drafts the Redmine summary (what changed, how it was tested,
   commits, follow-ups). The conductor hands it to the user to post; nobody
   posts it. Skip this step when the run is under a `bug-` or `task-` label:
   there is no ticket to post to.
5. End the run (delete `run.json`).

## feedback

```
scout (if the question is wide) → conductor judges the feedback → [gate] you approve
  → planner updates the plan → scribe drafts the reply
```

1. `scout` only if answering needs a wide look at the code.
2. The conductor judges each feedback point: accept, accept with change, or
   push back, each with the evidence.
3. **[gate]** the user approves the judgement.
4. `planner` updates the plan for accepted points.
5. `scribe` drafts the reply to the reviewer / ticket. The user sends it.
