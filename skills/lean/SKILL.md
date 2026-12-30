---
name: lean
description: "Take one ticket from plan to commit at low cost: the main session does the work, one independent reviewer checks the diff (for risky work the plan too), and a script runs the full tests. Use only when the user asks for the lean flow or types /orchestra:lean."
argument-hint: "<ticket>"
---

# Lean

You do the work yourself, from the plan to the commit. One independent reviewer checks it, a script says whether the
tests pass, and the user decides.

**Every turn costs money.** Send calls that don't need each other's results together, read only what you need, don't read
a file twice, and keep messages short.

## Rules

- If the ticket is unclear, or the plan is wrong or unsafe, ask before you change anything.
- Write a test for new behaviour first, and see it fail.
- Change only the files the plan names. If you need another file, an existing test or a dependency changed, ask.
- An approval covers only what was shown.
- Never work around a guard denial; if it blocks the plan, stop and report.

## 1. Start

Read together: `CLAUDE.md`, the ticket with all its comments, `.claude/plans/feature_<ticket>.md`, `.claude/orchestra.json`
and `.claude/orchestra/run.json`, as far as they exist, and `git status --short`. No ticket number: make up a label such as `task-20261230-cart-total`.
If a run is open for another ticket, or there are changes you don't know, ask how to go on. Then pick the path, say it in one line, and start the run:

- **Risky**, whatever the size: a change to data or schema, permissions, money, personal data, or the public interface of a
  shared package. All steps, and the reviewer also checks the plan.
- **Short**: a few lines, in one place, with a clear cause, and not risky. Fix it, check it as in step 3, then steps 4
  and 6 with the diff. No plan file and no reviewer.
- **Normal**: anything else. All steps.

If the work turns out bigger or riskier, switch to that path.

```bash
mkdir -p .claude/orchestra .claude/plans
printf '{"workflow":"lean","ticket":"%s","started":"%s"}\n' <ticket> "$(date -u +%FT%TZ)" > .claude/orchestra/run.json
rm -f .claude/orchestra/{claims.json,stopped.txt,agents.json,registered.jsonl}
grep -qx '.claude/orchestra/' .git/info/exclude 2>/dev/null || echo '.claude/orchestra/' >> .git/info/exclude
```

If `.claude/orchestra.json` has no `full_test_command`, find the command that runs **all** tests and save it there; the
guard asks the user.

## 2. Plan

Skip this if the plan is approved; for risky work whose `Status` doesn't say `reviewed`, have it reviewed first. Otherwise find what the ticket
touches: other callers, similar code, permissions, existing data; for a bug, the cause and its evidence. Write
`.claude/plans/feature_<ticket>.md`:

```markdown
# <ticket>: <title>
Status: draft

## Requirements
- R1: <in the ticket's own words, also those in its comments>

## Tasks
| ID | Task | Files | Test that fails without it |
|----|------|-------|----------------------------|

## Risks and open questions

## Findings (commit <short sha>)
- <file:line, or a search>: <fact, no opinion; at most 20 lines>
```

Risky: have it reviewed (step 5) and fix the blockers. Then show the tasks, risks and open questions, and **stop until the user
approves the plan**. After that, set `Status: approved (<date>)`, for risky work `approved (<date>), reviewed`. In a later session, use *Findings* instead of searching
again, but read a line again if its file changed since that commit.

## 3. Build

Do the tasks in order. Until step 4, run only the tests you need. Then check your diff against the ticket and `CLAUDE.md`, and
fix what you find.

## 4. Full test run

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/hooks/full_tests.py"
```

Give it a long timeout. Red: fix what you broke, and tell the user what isn't
yours. Run it again after the last change to the code.

## 5. Review

Start `orchestra:reviewer` with a brief in this order, and nothing about your solution, not even a summary:

1. The full text of the ticket and its comments.
2. `Before anything else, read and follow ${CLAUDE_PLUGIN_ROOT}/skills/lean/review.md.`
3. What to review, only as a place: the path of the plan; or `git diff <commit before the work>`, the new files in
   `git status --short`, and the path of the approved plan.

A requirement without a line: send the report back. `not covered` or a blocker: fix it. `not checked`: show it to the user.
After fixes, the **same** reviewer checks only those. Still a blocker after two rounds on one step: stop and ask the user.

## 6. Commit screen

Show one screen, in this order, and ask for the commit OK:

```
Tests:           the line full_tests.py printed
Read yourself:   up to 3 places, file:line, and why each is risky
Checked:         each requirement → how it was shown
Not checked:     what nobody covered
Impact:          other projects, one line each
```

After the OK, stage the files, then run `git commit` in a call of its own, so its question can show the test result. Never
push or merge. After the commit, or when the user stops the ticket, delete `.claude/orchestra/run.json` and say what the user
still has to do.

## Other agents

Work that needs no judgement is a command. Start another agent only when there is much to read for a short answer and you won't
open the same files yourself; it returns at most 15 lines with file:line.

- **The change is to something public, and `CLAUDE.md` lists the projects that use it:** one `orchestra:scout` per project, in
  parallel. A project that couldn't be read is reported as such, never as "no impact".
- **A bug with an unclear cause:** up to three `orchestra:debugger`, each trying to disprove one cause.
