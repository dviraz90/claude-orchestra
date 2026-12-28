# Orchestra 2.0 design

Status: draft for review, 2026-12-23. Written against v1.5.1.

**In one line: agents are dynamic, guards are fixed.** The conductor may design a new agent when
the existing 11 can't do a mission well. Whatever it designs, the agent runs under rules that
the conductor can choose but never write or loosen.

## Goals

- Fit the team to the mission, instead of fitting the mission to a fixed team.
- Pick model and effort per task, and prove the saving with evals.
- Reuse what worked: save the flow, never the results.
- Lose none of the safety that `orchestra_guard.py` gives today.

## Not goals

- Removing or renaming any of the 11 agents. They stay, as presets.
- Skipping a user gate. Plan approval and commit OK apply to every flow, saved or new.
- Caching answers, diffs or findings. The code changes, so old results can be wrong.

## Where 1.5.1 stands

- 11 specialists, each with a write scope enforced by role name.
- Any other agent is labelled `other`. During a run it can't push, commit, run tests or
  migrations, change dependencies, or touch `vendor/` and sensitive files. But it has **no write
  scope, no file ownership, and no deciding check**. This is the gap dynamic agents would fall into.
- The conductor can already pass Sonnet to `builder` for glue work. No other routing exists.
- One eval fixture, `discount-codes`, which starts from an approved plan.

---

## 1. Guards

A guard is a named rule set. One engine loads all of them; the Bash parser exists once.

| Guard | Enforces | Attached |
|---|---|---|
| `core` | No push, merge or commit; no `vendor/` or sensitive files; no migrations or dependency changes; report ends with a deciding check | Always |
| `read-only` | No writes; SELECT queries only | Default |
| `scoped-writer` | Writes only to the paths it was given | Agents that write |
| `select-only` | SELECT queries only | Agents that write files and also read the DB |
| `test-runner` | May run tests, one at a time | Agents that run tests |

`read-only` already includes the SELECT rule, as in 1.5.1. The conductor's own rules (the
"ask" gates) stay as they are and are not a guard an agent can receive.

### File format

JSON, in `guards/<name>.json`. The hook uses only the Python standard library, which has no
YAML parser, and it should stay free of dependencies.

```json
{
  "name": "scoped-writer",
  "grants": ["write"],
  "params": { "paths": "required" },
  "conflicts": ["read-only"],
  "prompt": "You may write only these paths: {paths}. If you need another file, report it as blocked."
}
```

`prompt` holds the soft half of the rule: what the agent is told. The other fields are the hard
half: what the engine enforces. Keeping both in one file stops them drifting apart.

### How guards combine

1. Every agent starts closed: no writes, no tests.
2. `scoped-writer` and `test-runner` each open one capability.
3. `core` is applied last and always wins. No guard or project config can remove it.
4. When rules disagree, the strictest wins: deny, then ask, then allow.
5. A conflicting set (`read-only` with `scoped-writer`) is rejected before the agent starts.

### The 11 agents as presets

| Agent | Guards besides `core` |
|---|---|
| scout, reviewer, auditor, data-finder, scribe | `read-only` |
| planner | `scoped-writer` on `.claude/plans/feature_*.md` |
| test-author | `scoped-writer` on `tests/**`, `**/tests/**` |
| builder | `scoped-writer` on its paths in `.claude/orchestra-owners`, with claims |
| debugger | `scoped-writer` on `test_files/**` |
| docs-keeper | `scoped-writer` on `docs/**/*.md` |
| tester | `test-runner` + `scoped-writer` on `test_files/**` |

---

## 2. Dynamic agents

### Assessment

The conductor must argue for a new agent. Models tend to say "a custom agent would be better"
nearly every time, so the default answer is no.

1. **Break down** the mission: skills, access and output for each part.
2. **Match** each part to the closest of the 11.
3. **Name the gap:** what would that agent do badly? No concrete answer means use the preset.
4. **Smallest fix first:** a better brief, then another guard, then a new agent.
5. **Design** it: mission, guards, model, effort, and how its result is checked.
6. **Register** it, then start it.

### Choosing guards

The conductor doesn't pick guards by feel. It answers a form, and a fixed table decides.

| Question | If yes |
|---|---|
| Does it write files? | `scoped-writer` + exact paths |
| Does it write files and read the DB? | also `select-only` |
| Does it run tests? | `test-runner` |
| None of these | `read-only` |

If a mission needs something no guard allows, the conductor stops and asks the user.

### Registration

The guard must know which rules *this* agent has, not only its role name. Entries live in
`.claude/orchestra/agents.json`, a folder only the conductor may write.

```json
{
  "perf-1": {
    "role": "query-optimizer",
    "base": "specialist-reader",
    "guards": { "read-only": {} },
    "model": "opus",
    "effort": "high",
    "gap": "debugger tests one cause; this compares several query plans",
    "check": "same query timed before and after"
  }
}
```

| Moment | Hook | What the engine does |
|---|---|---|
| Conductor starts the agent | `PreToolUse` on `Agent` | Reads `Registration: perf-1` from the brief's first line, and keeps it under the call's `tool_use_id`. Denies the start if the entry is missing, a guard is unknown, guards conflict, or paths are missing, sensitive or owned by another agent |
| Agent uses a tool | `PreToolUse` | Finds the call that started it (`toolUseId` in the agent's `.meta.json`), and from that its guards; then allows, asks or denies |
| Agent finishes | `SubagentStop` | Sends the report back once if the deciding check is missing; writes the spawn log line |

Agents that start together don't start in the order they were asked for, and `SubagentStart` doesn't
say which call started an agent, so binding by order isn't safe. The check of this is in
`FEATURES.md`, open question 7.

- Several agents may start at once.
- An agent whose registration can't be found is **read-only**. A missed step fails safely.
- The guards' `prompt` text goes into the brief. F18 confirms how the hook can add it.

### Two generic agent files

Dynamic agents run as `orchestra:specialist-reader` or `orchestra:specialist-writer`; the brief
carries the mission. The reader file also lists Write and Edit under `disallowedTools`, so
read-only agents keep two layers of protection, as the five read-only presets have today.
Neither may start agents of its own.

### Example

> "The orders report takes 40 seconds."

- **Closest preset:** `debugger`, which reproduces a bug or tests one candidate cause.
- **Gap:** this needs measuring, reading query plans and comparing several fixes.
- **New agent:** `query-optimizer`, `read-only`, Opus, high effort.
- **Check:** the same query timed before and after.
- **Handover:** it recommends, the user approves the plan, `builder` writes the fix. An index
  migration stays with the conductor, on the user's approval.

### Contracts

Each agent, preset or new, declares what it needs and what it promises (Design by Contract).

| Agent | Needs before it starts | Must be true when it ends |
|---|---|---|
| builder | approved plan, its paths assigned, red test seen for test-first tasks | its tasks done, only its paths changed |
| tester | exact command and expected outcome | the outcome was observed, not assumed |
| new agents | set in the registration entry | the entry's `check` passes |

The conductor confirms the needs before the start and re-runs the check at the end. An agent's
own word is never enough: the same brief can give a different result.

### Circuit breaker

After two failures on the same step, the conductor stops and asks the user, with what was tried.
The first failure may step the model up one row (section 3); the second opens the breaker.
This also caps `on_fail` loops in saved flows.

In 2.0 the user sees each new agent's design inside the plan approval, so there is no extra stop.

---

## 3. Model and effort routing

A small table instead of free judgment. These are starting values; the spawn log should correct them.

| Work | Model | Effort |
|---|---|---|
| Search, status, drafting text | Sonnet | low |
| Mechanical change that a test covers | Sonnet | medium |
| Normal feature work | Opus | medium |
| Unclear cause, wide impact, or hard to check | Opus | high |

- Start cheap only where a check can catch a failure.
- After one failed check, go up one row. Don't retry on the same row.
- Prefer fewer agents over cheaper agents: each one starts cold and re-reads its context.

---

## 4. Spawn log

JSON lines in `.claude/orchestra/log.jsonl`, joined by `agent_id`: a `start`, a `deny` for each
denied call, and a `stop` with model, tokens and result. Tokens are summed from the agent's
transcript. It holds no prompts, code or client data. Guards are added in 2.0, and effort once a
hook or transcript is shown to report it. Details: F11 in `FEATURES.md`.

It comes first because routing, flows and suggesting a new permanent agent all depend on it.

---

## 5. Saved flows

A flow is the path that worked: which agents, in what order, with which guards, and where it
stops for the user. `deliver` and `bugfix` are the first two. The library grows from there.

### Where

| Level | Path | Holds |
|---|---|---|
| Project | `.claude/orchestra-flows/` | New flows |
| Personal | `~/.claude/orchestra-flows/` | Flows that worked in two or more projects |
| Built-in | inside the plugin | Shipped flows |

Searched in that order. The project folder is kept out of git by default.

**Needs a guard change:** `.claude/orchestra-flows/**` is *not* conductor-only in 1.5.1 (the
README's `.claude/orchestra*` is broader than the code). Add it to
`DEFAULT_CONDUCTOR_ONLY_PATHS` and to the local git exclude.

### Format

Markdown, with a JSON block for the engine and short notes for the conductor. About 2 KB at most.

````markdown
# slow-query-fix

```json
{
  "match": { "type": "performance", "area": "database", "risk": "medium" },
  "status": "trusted",
  "runs": 4, "passed": 4,
  "steps": [
    { "agent": "query-optimizer", "guards": ["read-only"], "model": "opus", "effort": "high" },
    { "stop": "user approves the plan" },
    { "agent": "builder", "paths": "fill per mission", "model": "sonnet" },
    { "agent": "tester", "on_fail": "builder", "max": 2 },
    { "agent": "reviewer" },
    { "stop": "commit OK" }
  ]
}
```

Time the query before changing anything. Check the plan on production-like row counts.
````

### Life of a flow

1. The mission passes its final check.
2. The conductor cleans the flow: no detours, paths, ticket numbers or client names.
3. It is saved as `candidate`. The conductor may suggest it but doesn't run it directly.
4. After three passes it becomes `trusted`, and a strong match may skip the assessment.
5. One failure returns it to `candidate`. A change to one of its guards does too.

### Matching

Match on type, area, capabilities and risk, never on prompt text. "Add a column" and "drop a
column" read alike and carry very different risk. A script reads `INDEX.md` (one line per flow)
and gives the conductor the top three, so the token cost stays flat as the library grows.

### Rules for reuse

- Write paths are filled in fresh for each mission.
- Saved flows go through the same registration check as new ones.
- Every user stop is part of the flow and can't be removed.
- If a step finds something unexpected, the conductor leaves the flow and replans.

---

## 6. Memory

| Layer | Who writes it | Strength |
|---|---|---|
| Guards | The plugin and the user | Enforced |
| User memory: `CLAUDE.md` files | The user; the conductor may suggest a line | Instructions |
| Claude's memory: lessons, flows, stats | The conductor only | Hints, checked before use |

- Agents may end a report with `Lesson: …`. The conductor decides what to keep.
- Don't use Claude Code's per-agent `memory` field here. It is keyed by agent name, which
  scatters one-off agents, and it adds Write and Edit to the agent's tools.
- Each lesson has a date and its source mission, and is deleted when it proves wrong.
- Never store secrets or client data.
- When a dynamic role keeps passing, the conductor suggests it as a permanent agent. The user decides.

---

## 7. Releases

| Version | Content | Breaking |
|---|---|---|
| 1.6 | Spawn log; evals F04, F07, F08 | No |
| 1.7 | Guard engine and guard files, same behaviour | No |
| **2.0** | Dynamic agents: assessment, form, registration, contracts, circuit breaker; agent score, product analyst, security reviewer, meeting | **Yes** |
| 2.1 | Model and effort routing, with a score for each setup | No |
| 2.2 | Saved flows | No |
| 2.3 | Lessons; suggesting a new permanent agent | No |
| 2.4, 2.5 | Architect and DevOps agents | No |

`FEATURES.md` has the current order.

**Why 2.0 is the only major:** during a run, unregistered agents become read-only and must end
with a deciding check. The guard then denies what it allowed, which the README defines as breaking.

### Done when

**1.6**
- [ ] Every agent in a run is in the log, including failed and killed agents
- [ ] The evals cover a feature and a bugfix, with three trials each as the baseline

**1.7**
- [ ] All existing guard tests pass without edits
- [ ] No role name is hardcoded in the engine
- [ ] A new guard using existing checks needs only a JSON file and tests
- [ ] Existing `.claude/orchestra.json` overrides still work

**2.0**
- [ ] An unregistered agent can't write, run tests or skip the deciding check
- [ ] A start with missing, unknown or conflicting guards is denied with a clear reason
- [ ] Two dynamic agents running together each keep their own guards
- [ ] New eval fixture: a performance mission that none of the 11 fits well
- [ ] On the old fixtures, the conductor creates no new agent
- [ ] A step that fails twice stops and asks the user
- [ ] A builder isn't started before its contract's needs are met
- [ ] The last 2.0.0 rc passes at least as often as 1.7.1, at similar or lower cost per passed trial

**2.1**
- [ ] Eval pass rate is not lower than 2.0, and mean cost per passed trial is lower
- [ ] The log shows which row was used and every step up

**2.2**
- [ ] A repeated mission reuses its flow and still stops at both user gates
- [ ] A failed flow drops back to `candidate`

**2.3**
- [ ] A lesson from one run is offered in a later run and can be deleted by the user

If 2.0 misses its gate, 1.7.1 remains a complete product. Paid eval trials need the owner's OK.

---

## 8. Patterns behind the design

| Pattern | Here |
|---|---|
| Mediator | The conductor coordinates the agents |
| Protection Proxy | The guard sits between an agent and its tools |
| Factory + Registry | The form creates an agent; `agents.json` records it |
| Prototype | The 11 presets, copied and configured |
| Strategy | Model and effort routing |
| Template Method | A flow: fixed steps and stops, blanks to fill |
| State | `candidate` → `trusted` → back |
| Observer | The spawn log listens to hook events |
| Design by Contract | Needs and checks per agent |
| Circuit Breaker | Two failures on a step, then ask the user |
| Interface Segregation | Many small guards, so no agent gets access it doesn't need |

**Where the comparison with classes stops:** an agent isn't deterministic, creating one costs
tokens, and nothing type-checks a prompt. So use patterns freely inside the guard engine, which
is ordinary code, and sparingly between agents, where each layer costs money. Rules are composed
from guards; there is no agent inheritance.

---

## 9. Risks

| Risk | Answer |
|---|---|
| The conductor creates agents too often | It must name a gap; eval checks that old fixtures create none |
| The 1.7 refactor changes behaviour | It ships alone, with the existing tests unedited |
| Bash checks are heuristic, so `python -c` can still write files | Known limit, unchanged. Reader agents also lose Write and Edit |
| Cheap runs fail and get repeated | Measure cost per *passed* trial; step up after one failure |
| Flows go stale | Candidate and trusted states; a failure or a guard change resets them |

## 10. Open questions

1. **Binding under load (answered).** Yes, by the id of the Agent call: `FEATURES.md`, open question 7.
2. **Effort per call.** The docs describe a per-call `effort`, but the hook reference lists only
   `model` among the Agent tool's inputs. Confirm that it works and can be logged.
3. **Agent teams.** Do teammates trigger `SubagentStart` with an `agent_id`? Until proven, dynamic
   agents run as ordinary subagents only.
4. **Token counts.** The Agent tool's total covers only the last request. F11 sums the agent's
   transcript instead; confirm the transcript is complete when `SubagentStop` runs.

## Sources

- Repo at v1.5.1: `README.md`, `FEATURES.md`, `hooks/orchestra_guard.py`, `skills/conductor/`
- Claude Code docs: [hooks](https://code.claude.com/docs/en/hooks),
  [subagents](https://code.claude.com/docs/en/sub-agents),
  [memory](https://code.claude.com/docs/en/memory)
