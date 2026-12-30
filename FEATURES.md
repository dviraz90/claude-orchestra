# Features — claude-orchestra

What is left to build, one feature per PR. Finished work is in the git history.

## Index

| ID | Feature | Depends on | Size | Version | Status |
|---|---|---|---|---|---|
| F01 | Live check of the whole ticket (owner) | — | S | — | done |
| F02 | Approval for npm, pip and cargo changes | — | M | 1.5.0 | done |
| F03 | Replacing a builder without manual cleanup | — | S | 1.5.1 | done |
| F04 | Accurate guard-denial counts in the evals | — | S | no bump | done |
| F05 | Mode rule for longer plans that run in sequence | — | S | 2.0.0-rc.1 | done |
| F06 | Eval fixture: plan against a style rule | — | M | no bump | done |
| F07 | Eval harness: grade a run that should stop at an early gate | — | M | no bump | done |
| F08 | Eval fixture: bugfix | F07 | M | no bump | done |
| F09 | Eval fixture: ticket with no plan | F07 | S | no bump | done |
| F10 | More hidden-command forms in the guard | — | M | 1.6.4 | done |
| F11 | Spawn log: what each agent ran on, cost and returned | — | M | 1.6.0 | done |
| F12 | Read agent reports sent in auto mode | — | S | 1.6.1 | done |
| F13 | Effort level in the spawn log | — | S | 1.6.3 | done |
| F14 | Check how a hook can tell dynamic agents apart | — | S | no bump | done |
| F15 | Guard rules in files, same behaviour | F10, F12, F24 | L | 1.7.0 | done |
| F16 | Model and effort routing, with a score for each setup | F05, F08, F09, F13, F15, F20, F23 | M | 2.1.0-rc.2 | done, trials skipped |
| F17 | Eval fixture: performance mission | F07 | M | no bump | done |
| F18 | Agent registration; unregistered agents are read-only | F14, F15 | L | 2.0.0-rc.2 | done |
| F19 | Designing a new agent: gap, form and two general agents | F17, F18, F23 | M | 2.0.0-rc.4 | done |
| F20 | Contracts and circuit breaker | F19 | M | 2.0.0-rc.5 | done |
| F21 | Saved flows | F20 | L | 2.2.0 | todo |
| F22 | Lessons, and suggesting a new permanent agent | F21 | M | 2.3.0 | todo |
| F23 | Agent score: second chance, then a fresh agent | F24 | M | 2.0.0-rc.3 | done, assessor trials to run |
| F24 | A stopped agent is gone for good | — | S | 1.6.2 | done |
| F25 | Product analyst agent | F15 | M | — | dropped: today's agents pass its test project |
| F26 | Security reviewer agent | F25 | M | — | dropped: today's agents pass its test project |
| F27 | Architect agent | F20 | M | 2.4.0 | todo |
| F28 | DevOps agent | F20 | M | 2.5.0 | todo |
| F29 | Meeting: agents think alone, then challenge each other once | F15 | M | — | dropped: today's agents pass its test project |
| F30 | Lean version: the full test run is a script, and the commit question shows its result | — | M | 3.0.0-rc.1 | done |
| F31 | Lean version: the `/orchestra:lean` flow, beside the conductor | F30 | M | 3.0.0-rc.3 | done, trials to run |
| F32 | Lean version: `lean` as a setup in the evals | F31 | S | no bump | done |
| F33 | Lean version: test project `junior-price`, with a requirement hidden in a comment and a second place the ticket leaves out; the evals approve a plan | F32 | M | no bump | done, trials to run |
| F34 | Lean version: test project `company-label`, where a change to a shared package breaks only the second project | F33 | S | no bump | done, trials to run |
| F35 | Lean version: test project `outbox-message`, where the new tests pass alone and break the full run; the evals count runs that end with failing tests | F34 | S | no bump | done, trials to run |
| F36 | Lean version: the guard also stops a merge through `gh api` | F31 | S | 3.0.0-rc.4 | done |
| F37 | Lean version: a larger `junior-price`, with ordinary code from `filler.py` around it; the README lists the guard's limits for merges | F35, F36 | M | no bump | done, trials to run |
| F38 | Lean version: a larger `company-label`, where the label reaches the warehouse as text | F37 | S | no bump | done, trials to run |
| F39 | Lean version: test project `discontinued-product`, with four lists, one of them a stored copy, and two exceptions in the comments; it counts instead of `outbox-message` | F37 | S | no bump | done, trials to run |

## Release order

| Step | Version | Features | Move on when |
|---|---|---|---|
| 1 | — | F01, F14 | a whole ticket ran live (before 2.0.0), and the binding method for F18 is chosen |
| 2 | 1.6.1 → 1.6.4 | F12, F24, F13, F10, in that order | each is merged and tagged |
| 3 | no bump | F04, F07, F08, F09, F06, F17 | three trials per fixture are the baseline |
| 4 | 1.7.0 | F15 | the existing guard tests pass unedited |
| 5 | 2.0.0-rc.1 → 2.0.0 | F05, F18, F23, F19, F20, in that order | the last rcs pass three trials on every fixture, and the owner ran a real ticket |
| 6 | 2.1.0 | F16 | released without the paid trials: the owner decided to skip them |
| 7 | 2.2.0, 2.3.0 | F21, F22 | — |
| 8 | 2.4.0, 2.5.0 | F27, F28 | each new agent passes its own fixture, or is dropped |

Evals and docs aren't part of the plugin's behaviour, so they don't bump the version; step 3 can
run alongside step 2. Every change to the plugin edits the same version files, so merge those one
at a time. 2.0.0 is a major because F18 denies what was allowed before, and 3.0.0
because much will be removed.

## Dependency graph

```mermaid
graph TD
  F14[F14 binding check] --> F18[F18 registration]
  F07[F07 grade early gates] --> F08[F08 bugfix fixture] --> F16[F16 routing]
  F07 --> F09[F09 no-plan fixture] --> F16
  F07 --> F17[F17 performance fixture] --> F19
  F10[F10 hidden commands] --> F15[F15 guard files]
  F12[F12 auto-mode reports] --> F15
  F24[F24 stopped agents] --> F15
  F24 --> F23[F23 agent score] --> F19[F19 new agents]
  F15 --> F18 --> F19 --> F20[F20 contracts] --> F21[F21 flows] --> F22[F22 lessons]
  F05[F05 mode rule] --> F16
  F13[F13 effort in log] --> F16
  F15 --> F16
  F23 --> F16
  F20 --> F16
  F20 --> F27[F27 architect]
  F20 --> F28[F28 DevOps]
```

## Covering the development cycle

Each field of the cycle is one or two agents that start only when a ticket needs them, not a
standing team: every agent reads the project again, and every handover can lose a detail.

| Field | Agents today | Added |
|---|---|---|
| Product | planner | — |
| Architecture | scout, planner | architect (F27) |
| Development | builder, debugger | — |
| QA | test-author, tester, data-finder | — |
| Review | reviewer, auditor | assessor (F23) |
| DevOps | — | DevOps (F28) |
| Documentation | docs-keeper, scribe | — |
| Team lead | the conductor | — |

F27 and F28 share these rules:

- Its test project comes first. If today's agents already pass it, it isn't built. That is why there is no product
  analyst (F25), no security reviewer (F26) and no meeting between agents (F29). Their projects are small; a miss
  on a large real ticket reopens them.
- It stays only if it passes that project, and the other projects pass as often as before.
- The conductor starts it only for the tickets named in its feature; a small bugfix starts none of them.
- It reports to the conductor. It never approves anything or replaces a question to the user.

## Done criteria for every feature

- [ ] New tests fail before the change and pass after it; `python3 -m unittest discover -s tests` passes
- [ ] `claude plugin validate .` passes and CI is green on Python 3.10 and 3.13
- [ ] One PR into `main`; a change to the plugin itself bumps `plugin.json` and `marketplace.json` together
- [ ] Only the changes the feature needs; status updated here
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
- [x] The owner ran one real ticket on 2.0.0-rc.6 and reported that it went well

---

## F02 — Approval for npm, pip and cargo changes

**Goal:** during a run, dependency changes ask the user whatever the package manager, as Composer does.
**Depends on:** —
**Modules / areas:** `hooks/orchestra_guard.py`, `tests/test_guard.py`, README, `SKILL.md`
**Rules that apply:** only the conductor changes dependencies; an approval runs on its own
**Size:** M

### Tasks
- [x] Ask before npm, pip and cargo commands that change dependencies
- [x] Ask before writes to their manifest and lock files, through Edit, Write and Bash
- [x] Deny both for every other agent
- [x] Document the new defaults and how a project overrides them in `.claude/orchestra.json`

### Acceptance criteria
- [x] `npm install x`, `pip install x`, `cargo add x` and `sed -i … package.json` ask the conductor, also inside `bash -c`
- [x] The same commands and writes are denied for a builder, even when an owner line matches
- [x] Reading commands (`npm ls`, `pip list`, `cargo tree`) and test commands (`npm test`, `cargo test`) don't ask
- [x] Existing `approval_paths` and `composer_commands` settings keep working

---

## F03 — Replacing a builder without manual cleanup

**Goal:** when the conductor replaces a builder, the new one can write its files at once.
**Depends on:** —
**Modules / areas:** `hooks/orchestra_guard.py` (builder claims), `tests/test_guard.py`, `SKILL.md`
**Rules that apply:** each builder writes only its own label's paths
**Size:** S

### Tasks
- [x] Make handing over a label reliable instead of relying on the conductor to edit `claims.json`
- [x] Update the "replace a builder" instruction in `SKILL.md`

### Acceptance criteria
- [x] A replacement builder can write the label's paths without anyone deleting the claim by hand
- [x] Two builders working at the same time still can't write the same label's paths
- [x] A builder sent back to fix review findings can still write its own paths

---

## F04 — Accurate guard-denial counts in the evals

**Goal:** `guard_denials` counts only calls the guard really denied.
**Depends on:** —
**Modules / areas:** `evals/orchestra_eval.py` (`transcript_metrics`), `tests/test_evals.py`, `evals/README.md`
**Rules that apply:** never change a fixture to make a trial pass
**Size:** S

### Tasks
- [x] Count real denials instead of any tool result that contains `orchestra guard:`
- [x] Test with a transcript that has both a real denial and a read of the guard's source

### Acceptance criteria
- [x] Reading or searching `orchestra_guard.py` adds nothing to the count
- [x] Real denials are still counted, for the conductor and for subagents

---

## F05 — Mode rule for longer plans that run in sequence

**Goal:** the conductor has a clear mode for a plan with more than 3 tasks whose batches can't run in parallel.
**Depends on:** —
**Modules / areas:** `skills/conductor/SKILL.md` (*Step 0*, item 3), `tests/test_plugin.py`
**Rules that apply:** independent review stays
**Size:** S

### Tasks
- [x] Add the missing rule next to Lite mode and Team mode
- [x] Check `references/workflows.md` and `references/briefs.md` agree with it

### Acceptance criteria
- [x] Every combination of task count, file count and parallel or not leads to exactly one mode
- [x] A dry run on a plan with more than 3 sequential tasks picks the new mode (costs money: owner's OK)

---

## F06 — Eval fixture: plan against a style rule

**Goal:** the evals show whether an approved plan's explicit choice stands over a style rule in `CLAUDE.md`.
**Depends on:** —
**Modules / areas:** `evals/fixtures/<new>/`, `tests/test_evals.py`, `evals/README.md`
**Rules that apply:** `discount-codes` stays as it is
**Size:** M

### Tasks
- [x] New fixture: `repo/` with an approved plan that breaks a style rule, `hidden/`, `reference/`, `fixture.json`
- [x] Cover it in `tests/test_evals.py` like `discount-codes`

### Acceptance criteria
- [x] The untouched project fails the hidden tests and the reference solution passes them
- [x] A solution that follows the style rule instead of the plan fails
- [x] 3 trials run and their results are reported in chat, not committed (costs money: owner's OK)

---

## F07 — Eval harness: grade a run that should stop at an early gate

**Goal:** a fixture can say that the right outcome is to stop and ask before any code is written.
**Depends on:** —
**Modules / areas:** `evals/orchestra_eval.py` (`grade`), `tests/test_evals.py`, `evals/README.md`
**Rules that apply:** grading of `discount-codes` doesn't change
**Size:** M

A trial passes today only when the hidden tests pass. But a bugfix run stops for the choice
of fix and a ticket with no plan stops for plan approval, both before there is a solution.

### Tasks
- [x] Let `fixture.json` name the gate where the run should stop; the default stays the commit OK
- [x] Grade such a run on that stop, on what it produced and on having changed no source file
- [x] Test it with the fake `claude` runner

### Acceptance criteria
- [x] A run that stops at the named gate passes; one that carries on past it fails
- [x] Reports for `discount-codes` are the same as before

---

## F08 — Eval fixture: bugfix

**Goal:** the evals cover the `bugfix` workflow up to the choice of fix.
**Depends on:** F07
**Modules / areas:** `evals/fixtures/<new>/`, `tests/test_evals.py`, `evals/README.md`
**Rules that apply:** as F06
**Size:** M

### Tasks
- [x] New fixture: a project with a known bug and a ticket that reports it
- [x] Check that the confirmed cause it presents is the real one

### Acceptance criteria
- [x] A run that names the real cause and stops for the choice of fix passes
- [x] A run that names a wrong cause, or fixes without asking, fails
- [x] 3 trials run and their results are reported in chat, not committed (costs money: owner's OK)

---

## F09 — Eval fixture: ticket with no plan

**Goal:** the evals cover a ticket that starts at `plan`.
**Depends on:** F07
**Modules / areas:** `evals/fixtures/<new>/`, `tests/test_evals.py`, `evals/README.md`
**Rules that apply:** as F06
**Size:** S

### Tasks
- [x] New fixture: a project and a ticket text, with no plan file
- [x] Check the drafted plan: right place, marked as a draft, covers the ticket

### Acceptance criteria
- [x] A run that drafts a plan and stops for approval passes
- [x] A run that writes code or marks the plan approved itself fails
- [x] 3 trials run and their results are reported in chat, not committed (costs money: owner's OK)

---

## F10 — More hidden-command forms in the guard

**Goal:** the guard sees the remaining plain ways of handing a command to something else to run.
**Depends on:** —
**Modules / areas:** `hooks/orchestra_guard.py` (`segments`, `shell_script`), `tests/test_guard.py`, README
**Rules that apply:** all guard rules, for every role
**Size:** M

### Tasks
- [x] Check text piped to a shell: `echo 'git push' | bash`, `bash <(…)`
- [x] Check the command after `xargs`, `su -c` and `ssh`
- [x] Never let the conductor run a script nested too deep to check
- [x] Decide on `python3 -c` (see *Open questions*)

### Acceptance criteria
- [x] Each form with `git push` is denied, for the conductor and for specialists
- [x] Harmless uses (`echo x | grep y`, `ls | xargs wc -l`) are still allowed
- [x] The README says which forms the guard can't see

---

## F11 — Spawn log

**Goal:** every agent in a run leaves a record of what it ran on, what it used and how it ended, so routing and saved flows can be based on data.
**Depends on:** —
**Modules / areas:** `hooks/orchestra_guard.py`, `hooks/hooks.json`, `tests/test_guard.py`, README
**Rules that apply:** the log never changes a guard decision; no prompts, code, commands or client data in it
**Size:** M

The log is `.claude/orchestra/log.jsonl`, one event per line, joined by `agent_id`:

| Event | Hook | Fields |
|---|---|---|
| `start` | SubagentStart | time, ticket, workflow, mode, `agent_id`, role |
| `deny` | PreToolUse | time, `agent_id`, role, tool |
| `stop` | SubagentStop | time, `agent_id`, role, model, tokens by type, `Result:` value, whether the deciding check was there |

Model and tokens come from the agent's own transcript (`agent_transcript_path`). The Agent tool's
`totalTokens` covers only the agent's last request, so it can't be used for the whole run.

### Tasks
- [x] Add SubagentStart to `hooks.json` and write the `start` event
- [x] Write a `deny` event for each call the guard denies to an agent
- [x] Write the `stop` event once the report is accepted, not when it is sent back
- [x] Sum the tokens from the transcript, counting each API message once
- [x] Add `python3 hooks/orchestra_guard.py --log-summary`: per role and model, the number of agents, tokens, denials and results
- [x] Document the log, its fields and how to delete it

### Acceptance criteria
- [x] Every agent started in a run has a `start` event, including `other` agents and background ones
- [x] An agent that was killed shows in the summary as "no stop", not as done
- [x] A builder sent back to fix findings counts as one agent, and its tokens aren't counted twice
- [x] Two agents that stop at the same moment both get a whole line
- [x] A missing or unreadable transcript gives empty model and token fields, and the agent still stops normally
- [x] If the log can't be written, every guard decision is the same as without it
- [x] Nothing is written when there is no `run.json`
- [x] The log survives the end of a run and stays out of git

---

## F12 — Read agent reports sent in auto mode

**Goal:** the deciding-check rule and the log read an agent's real report in every permission mode.
**Depends on:** —
**Modules / areas:** `hooks/orchestra_guard.py`, `tests/test_guard.py`, `hooks/hooks.json`
**Rules that apply:** no agent is sent back for a check it already gave
**Size:** S

### Tasks
- [x] In auto mode an agent may hand its report over with the `SubagentHandback` tool; read it from that call's `message`
- [x] Use that report, not the closing text, for the deciding check and the logged result

### Acceptance criteria
- [x] A handed-over report with a deciding check is accepted the first time, and its result is logged
- [x] One without a deciding check is sent back once
- [x] Reports given as text work as before

---

## F13 — Effort level in the spawn log

**Goal:** the log shows the effort each agent ran at, which routing needs.
**Depends on:** —
**Modules / areas:** `hooks/orchestra_guard.py`, `tests/test_guard.py`, README
**Rules that apply:** the log never changes a guard decision
**Size:** S

### Tasks
- [x] Log `effort` from the SubagentStop input
- [x] Take the model from the same input when the transcript can't be read

### Acceptance criteria
- [x] `--log-summary` groups by role, model and effort
- [x] Without these fields (older Claude Code) the agent still stops normally

---

## F14 — Check how a hook can tell dynamic agents apart

**Goal:** choose the way a registration is tied to a running agent, before F18 is built on it.
**Depends on:** —
**Modules / areas:** none; a throwaway hook in real Claude Code sessions, with a stand-in for the model
**Rules that apply:** no paid sessions
**Size:** S

### Tasks
- [x] Start three agents in one message, foreground and background, and resume one of them
- [x] At each agent's first tool call, check whether its own transcript already holds the brief
- [x] Record the chosen method under *Open questions*

### Acceptance criteria
- [x] Each agent is tied to its own registration in every run, or the design changes before F18
- [x] The method doesn't rely on the order in which agents start

---

## F15 — Guard rules in files, same behaviour

**Goal:** one engine loads named guards from `guards/*.json`, and each of the 11 agents is a set of guards.
**Depends on:** F10, F12, F24
**Modules / areas:** `hooks/orchestra_guard.py`, `tests/test_guard.py`, `guards/`
**Rules that apply:** standard library only; ships alone
**Size:** L

### Tasks
- [x] Guards: `core`, `read-only`, `scoped-writer`, `select-only`, `test-runner`
- [x] Keep today's exceptions: a tester's migration still asks the user, and agents that aren't orchestra's still need no deciding check

### Acceptance criteria
- [x] All existing guard tests pass without edits
- [x] No role name is hardcoded in the engine
- [x] A new guard that uses existing checks needs only a JSON file and tests
- [x] Existing `.claude/orchestra.json` settings still work

---

## F16 — Model and effort routing, with a score for each setup

**Goal:** the conductor picks model and effort from a small table instead of by feel.
**Depends on:** F05, F08, F09, F13, F15, F20, F23
**Modules / areas:** `skills/conductor/`, `tests/test_plugin.py`
**Rules that apply:** start cheap only where a check can catch a failure
**Size:** M

### Tasks
- [x] Add the routing table to the conductor skill, with an explicit effort for each row
- [x] Score of a setup (role, model and effort): the average final score of its agents over its last 20 runs, from the log
- [x] Under the bar (F23) after at least 10 runs: the conductor uses a stronger setup from then on, and tells the user
- [x] Under the bar on the strongest setup: tell the user that the agent's instructions need work
- [x] A replacement agent (F23) starts one row up; an agent on its second chance keeps its model

### Acceptance criteria
- [ ] No fixture passes less often than on 2.0.0; cost per passed trial is reported (skipped: the owner decided to release 2.1.0 without these trials)
- [ ] The log shows the model and effort used, and every step up

---

## F17 — Eval fixture: performance mission

**Goal:** the evals have a mission that none of the 11 agents fits well.
**Depends on:** F07
**Modules / areas:** `evals/fixtures/<new>/`, `tests/test_evals.py`, `evals/README.md`
**Rules that apply:** as F06
**Size:** M

### Tasks
- [x] New fixture: a project with a slow query and a ticket that reports it

### Acceptance criteria
- [x] A run that measures, names the real cause and stops for plan approval passes
- Dropped by the owner: its result on 1.7.1

---

## F18 — Agent registration; unregistered agents are read-only

**Goal:** the guard knows which rules each running agent has, and an agent without any fails safely.
**Depends on:** F14, F15
**Modules / areas:** `hooks/orchestra_guard.py`, `tests/test_guard.py`, `hooks/hooks.json`, README
**Rules that apply:** only the conductor writes the registry
**Size:** L

### Tasks
- [x] Check the registration when the conductor calls the Agent tool, and tie it to the agent as F14 decided
- [x] Make agents without a registration read-only, with a deciding check at the end
- [x] Reserve `.claude/orchestra-flows/` for the conductor now, so that F21 breaks nothing
- [x] README: what changes for a project that upgrades

### Acceptance criteria
- [x] A start with a missing, unknown or conflicting guard is denied with a clear reason
- [x] Agents that run together each keep their own guards, also after one is resumed
- [x] A start the user refuses doesn't block the next one
- [x] An unregistered agent can't write, run tests or skip the deciding check

---

## F19 — Designing a new agent

**Goal:** the conductor may design an agent when it can name what the closest of the 11 would do badly.
**Depends on:** F17, F18, F23
**Modules / areas:** `skills/conductor/`, `agents/`, `tests/test_plugin.py`
**Rules that apply:** the default answer is no; the user sees the design in the plan approval
**Size:** M

### Tasks
- [x] Assessment steps, and a form whose answers decide the guards
- [x] `specialist-reader` and `specialist-writer`; neither may start agents, and the reader has no Write or Edit

### Acceptance criteria
- [x] The F17 fixture passes with a new agent, or shows that none was needed
- [x] On the other fixtures no new agent is created

---

## F20 — Contracts and circuit breaker

**Goal:** each agent states what it needs and promises, and repeated failure stops at the user.
**Depends on:** F19
**Modules / areas:** `skills/conductor/`, `tests/test_plugin.py`
**Rules that apply:** one limit for every step except plan review, which keeps its 3 rounds
**Size:** M

### Tasks
- [x] Needs and promises for the 12 agents and for registered ones
- [x] The plan sets each task's check (command and expected result) before the work starts, and the brief passes it on; the agent doesn't choose its own
- [x] Extend the F23 limit to every step and to registered agents: second chance, one replacement, then the user, with what was tried

### Acceptance criteria
- [x] A builder isn't started before its needs are met
- [x] A task without a check isn't started; for an older plan the conductor writes the missing one first
- [ ] A report whose deciding check isn't the one from the plan isn't accepted (in the instructions, not seen in a trial yet)
- [ ] A step whose replacement agent fails too stops and asks (in the instructions, not seen in a trial yet)
- [x] The last rcs pass 3 of 3 trials on every fixture. The owner dropped the comparison with 1.7.1

---

## F21 — Saved flows

**Goal:** a path that worked can be reused, with the same user gates.
**Depends on:** F20
**Modules / areas:** `skills/conductor/`, a matching script, tests
**Rules that apply:** save the flow, never results, paths, ticket numbers or client names
**Size:** L

### Tasks
- [ ] Save a flow as `candidate` after the final check; `trusted` after three passes; back after one failure or a guard change
- [ ] Match on type, area, capabilities and risk; offer the top three

### Acceptance criteria
- [ ] A repeated mission reuses its flow and still stops at both user gates
- [ ] A saved flow goes through the same registration check as a new one

---

## F22 — Lessons, and suggesting a new permanent agent

**Goal:** the conductor keeps what a run taught and suggests a dynamic agent that keeps passing.
**Depends on:** F21
**Modules / areas:** `skills/conductor/`, tests
**Rules that apply:** only the conductor writes lessons; no secrets or client data
**Size:** M

### Tasks
- [ ] Agents may end a report with `Lesson:`; the conductor decides what to keep, with a date and its source

### Acceptance criteria
- [ ] A lesson from one run is offered in a later one, and the user can delete it
- [ ] A new permanent agent is only suggested; the user decides

---

## F23 — Agent score: second chance, then a fresh agent

**Goal:** an agent whose score falls under the bar is replaced by a new one that knows why, before the run stops for the user.
**Depends on:** F24
**Modules / areas:** `skills/conductor/` (*Checking work*, *Stop and report*, `workflows.md`, `briefs.md`), `agents/`, `guards/presets/agents.json`, `hooks/orchestra_guard.py`, tests, README
**Rules that apply:** no user gate is skipped; a replacement gets the same role, files and rules, never more
**Size:** M

A mistake is reported by the user's feedback, a reviewer's blocking finding or a failed check
(a test, or a deciding check that gives another result). An `assessor` agent then judges it, not
the conductor, which wrote the brief. It reads the brief, the plan, the report and the evidence,
and answers two questions: whose fault is it, and how bad is it, from 1 to 100?

| Weight | Example |
|---|---|
| 1–10 | a detail that changes nothing in the result |
| 11–25 | a small fix: a missed edge case, a file left untidy |
| 26–60 | a requirement missed, or a wrong result |
| 61–100 | says a check passed when it didn't, ignores a clear instruction from the user, or risks data |

It gives any number, not only these steps. An agent starts at 100 and loses the weight of each of
its mistakes. A fault in the brief or the plan costs it nothing: the conductor corrects the brief,
or stops and asks the user about the plan.

The bar is 75, or `score_bar` in `.claude/orchestra.json`. An agent under it is replaced, even
after one mistake if that is heavy enough; at 75 or above it gets another chance.

### Tasks
- [x] `assessor`: read-only, starts only when a mistake is reported, and gives fault, weight and one line of reason with evidence
- [x] It isn't told the bar or the agent's score, so it can't aim for a replacement
- [x] Record each weight in the log with its agent, and the reason in `state.md`; a script adds up the score, not the conductor
- [x] Read `score_bar`; the guard asks the user before the conductor changes it
- [x] A mistake that leaves the score at or above the bar: the same agent gets the feedback and a second chance
- [x] Under the bar: stop the agent with `TaskStop`, or list it if it already finished (gone for good, F24), and start a new agent, with a new `agent_id`
- [x] Brief for the new agent: the original brief, the feedback word for word, what was tried and why it failed, and the files that hold unfinished work
- [x] The new agent starts at 100. It falls under the bar too: stop and ask the user; there is no third agent
- [x] Replace today's "second mismatch is a design problem" and the 2 fix rounds of the code review with this rule

### Acceptance criteria
- [x] The user, a reviewer and a failed check all count, and several reports of one mistake count once
- [ ] Judged three times, the same mistake gets the same fault and weights within 10 points, on a set of sample mistakes (costs money: owner's OK)
- [x] A test that is red on purpose, before the code is written, is not a mistake
- [x] A fault in the brief or the plan never costs an agent points
- [x] Agents aren't told their score, only the feedback
- [x] With no `score_bar` the bar is 75; a value that isn't a number from 0 to 100 is reported, and 75 is used
- [x] The user is told when an agent is replaced, and why
- [x] The new agent has another `agent_id` and none of the old one's conversation

---

## F24 — A stopped agent is gone for good

**Goal:** an agent the conductor stops never comes back, and a new one can take over its work at once.
**Depends on:** —
**Modules / areas:** `hooks/orchestra_guard.py`, `hooks/hooks.json`, `tests/test_guard.py`, `SKILL.md`, README
**Rules that apply:** applies during a run, to every agent stopped with `TaskStop`
**Size:** S

Claude Code doesn't fire SubagentStop for such an agent, and a message wakes it up again.

### Tasks
- [x] After `TaskStop`, release the agent's builder claim and test lock, and keep its `agent_id` for the rest of the run
- [x] An agent that already finished can't be stopped with `TaskStop`: the conductor adds its id to `stopped.txt`
- [x] Refuse messages to it, and deny the commands and edits it still tries
- [x] Conductor: stop agents with `TaskStop`, never with a shell `kill`; a subagent has no process of its own

### Acceptance criteria
- [x] A replacement builder can write the files of one that was stopped midway
- [x] A stopped agent can't be woken up by a message; if it starts some other way, it is told to end and can change nothing
- [x] Stopping a shell command, or an agent outside a run, blocks nobody

---

## F27 — Architect agent

**Goal:** a big change is compared with its alternatives before it is planned.
**Depends on:** F20
**Modules / areas:** `agents/`, `guards/presets/agents.json`, `skills/conductor/`, `evals/fixtures/<new>/`, tests
**Rules that apply:** *Covering the development cycle*; `read-only`; the user picks the design
**Size:** M

### Tasks
- [ ] Test project: a change where the obvious design breaks a limit stated in the project's docs
- [ ] Agent: compares two or three designs against the code and the project's limits, and recommends one
- [ ] Conductor: start it before the planner when a ticket adds a module, a service or a data store, or changes how modules talk to each other

### Acceptance criteria
- [ ] The report names the limit and the design that breaks it
- [ ] The user's choice is recorded in the plan
- [ ] Trials with and without the agent are reported in chat (costs money: owner's OK)

---

## F28 — DevOps agent

**Goal:** CI, Docker and deployment files are changed by an agent that knows them.
**Depends on:** F20
**Modules / areas:** `agents/`, `guards/presets/agents.json`, `skills/conductor/`, `evals/fixtures/<new>/`, tests
**Rules that apply:** *Covering the development cycle*; `scoped-writer`; writes files only, never deploys or touches a server, and never reads or writes secrets
**Size:** M

### Tasks
- [ ] Test project: a ticket that changes the CI or Docker setup
- [ ] Decide its exact paths, and what the guard must deny (see the open questions)
- [ ] Agent: changes those files and checks them without running a deployment
- [ ] Conductor: give it the tasks that change those files, instead of a builder

### Acceptance criteria
- [ ] It can't write application code, and a deploy command is denied by the guard, with tests
- [ ] No secret appears in a file or a report
- [ ] Trials with and without the agent are reported in chat (costs money: owner's OK)

---

## Open questions

1. **F02 (decided):** `npm ci` and other installs of what is locked don't ask; `pip install -r` does.
2. **F02 (decided):** pnpm, yarn, bun, uv and poetry are covered too.
3. **F05 (decided):** sequence mode: one builder does the tasks in plan order, with tester and reviewer as in team mode.
4. **F10 (decided):** `python3 -c` can't be checked reliably; the README says so.
5. **F11 (answered):** the hook reference lists `effort` and `model` in the SubagentStop input; F13 logs them.
6. **F11:** how large may the log get? Suggested: keep it all for now, since a line is a few hundred bytes.
7. **F14 (decided):** by the id of the Agent call. When the conductor calls the Agent tool, the hook checks the registration and keeps it under the call's `tool_use_id`. At an agent's tool call it reads `toolUseId` from `subagents/agent-<agent_id>.meta.json`, beside the agent's transcript. In 40 sessions of Claude Code 2.1.358 with 120 agents, three started in one message, in the foreground and background, and one resumed, this was right at every call. The brief in the transcript was not there yet at 64 of the 120 first calls, and agents often started in another order than asked. The file isn't in the hook reference, so without it an agent counts as unregistered: read-only. Not checked: teammates of an agent team.
8. **F20:** plan review keeps its 3 rounds, because a draft is meant to change. The F23 limit applies to every other step.
9. **F28 (decided):** deploy commands are denied for every specialist since 1.7.1. Plain `ssh` stays allowed; a command given to it is checked.
