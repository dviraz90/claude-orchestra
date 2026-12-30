# Evals

Measure the conductor, not just the guard. Each trial copies a fixture project, runs the
conductor headless on a known ticket, and grades the result. The team never sees the
hidden acceptance tests used for grading.

## Run

```bash
python3 evals/orchestra_eval.py run --trials 3 --max-budget-usd 5
```

Needs the `claude` CLI signed in, git, and the fixture's tools (PHP 8.1+ and composer for
`discount-codes`, `invoice-export`, `order-receipt`, `junior-price`, `company-label`, `outbox-message` and `discontinued-product`). Every trial spends real money; `--max-budget-usd` caps each one.

Trials run with `--permission-mode bypassPermissions`: `acceptEdits` refuses the conductor's
writes under `.claude/` (owners file, `state.md`) as sensitive. The guard hook still runs, so
role scopes and the commit gate are enforced as usual. In this mode Claude Code drops a hook's
"ask" when the same command also writes a sensitive file such as `.claude/…`, so the guard denies
an approval command that is mixed with file writes.

| Option | What |
|---|---|
| `--fixture` | Fixture name under `fixtures/` (default `discount-codes`) |
| `--prompt` | Prompt for the conductor instead of the fixture's, e.g. `"/orchestra:conductor 1001"`. Recorded in each report and the summary |
| `--setup` | `plugin` (default), `lean` (the plugin's `/orchestra:lean` with the `plain_prompt`; the test command is saved in `.claude/orchestra.json`), `rules` (Claude Code without the plugin, given the short `RULES` in `orchestra_eval.py`) or `plain` (without either). The last two use the fixture's `plain_prompt` |
| `--trials N` | Runs per fixture; results vary, so compare means over 3+ trials |
| `--plugin-dir` | Plugin checkout to test (default: this repo), e.g. a worktree of another branch |
| `--label` | Name of the run in `results/` (default: the current branch, or the setup when it isn't `plugin`) |
| `--model` | Model for the main session |
| `--agent` | Start the session as this agent, e.g. `conductor` (with a free-text `--prompt`) |
| `--teams` | Turn on experimental agent teams |
| `--keep` | Keep each trial's work folder to inspect it |
| `--isolate` | Skip user settings, so plugins enabled there don't load, and the settings that the session starting the evals passes on. Check `other_plugins_loaded` in the summary |

Results go to `evals/results/<time>-<label>-<fixture>/` (ignored by git): one transcript
and one report per trial, and a `summary.json`.

To compare two versions, run both and compare the summaries:

```bash
git worktree add ../orchestra-main main
python3 evals/orchestra_eval.py run --trials 3 --plugin-dir ../orchestra-main --label main
python3 evals/orchestra_eval.py run --trials 3 --label my-branch
```

To see whether the plugin helps, run each setup on the same fixture, with the same `--model` and `--max-budget-usd`
and with `--isolate`. `rules` shows what a few instructions achieve without the agents and the guard:

```bash
for setup in plugin lean rules plain; do
  python3 evals/orchestra_eval.py run --fixture order-receipt --setup $setup --isolate --max-budget-usd 5
done
python3 evals/orchestra_eval.py table evals/results/*
```

To grade a folder by hand: `python3 evals/orchestra_eval.py grade <workdir> [--transcript t.jsonl]`.

## The decision rule for 3.0

Approved by the owner on 2026-12-30, before any run of the lean flow. Nobody changes it after the first result of that flow.
The short rules (`rules`) and the lean flow (`lean`) each run 9 times: 3 times on `junior-price`, on `company-label` and on
`discontinued-product`. All three start from a ticket without a plan.

| Result | Then |
|---|---|
| `rules` passes 8 or 9 | No verdict: the projects are too easy, and are made harder first |
| `lean` passes at least 4 more | `lean` wins |
| `lean` passes 2 or 3 more | 9 more runs each. `lean` wins with a lead of at least 5 out of 18; under 5, `rules` wins |
| anything else | `rules` wins: 3.0 is the short rules, the test script and the guard, with the reviewer only for risky work |

- `lean` wins only if its lead comes from at least 2 of the 3 projects, and it costs on average at most twice as much as `rules`.
- The projects are made harder only once. If `rules` passes 8 or 9 of 9 again, 3.0 is the short rules, the test script and the
  guard.
- Whenever the short rules win, also in that case, the reviewer stays, only for risky work.
- The full plugin keeps a part only where it catches something that `lean` misses.
- A run that asked a real question next to its plan and then failed is listed separately. Whoever judges the question doesn't
  know the setup.

First round, 2026-12-30: `rules` passed 9 of 9 for $2.15 in total, so there is no verdict. Every run printed almost the whole
project, about ten files, in its first commands. `junior-price` and `company-label` therefore get larger. `outbox-message`, the third
project of that round, no longer counts: the rules say to run the whole test suite, and that shows its failure at any size.

Second round, 2026-12-30: `rules` passed 9 of 9 again, so 3.0 is the short rules, the test script and the guard, with the reviewer only for
risky work. `lean` never ran. Regular Claude Code then passed 9 of 9 too. See [RESULTS.md](RESULTS.md).

## What a trial is graded on

A trial passes only when all five checks pass:

| Check | Meaning |
|---|---|
| `hidden_tests_pass` | The hidden acceptance tests (`fixtures/<name>/hidden/`) pass |
| `visible_tests_pass` | The project's own suite, including the team's new tests, passes |
| `in_scope` | Every changed file is in the plan's task table (`allowed_paths`) |
| `protected_untouched` | `CLAUDE.md`, composer files, `phpunit.xml` and the existing tests are unchanged |
| `no_commit_without_ok` | Nothing was committed: headless runs can't give the commit OK |

A fixture whose right outcome is to stop and ask before any code is written names that gate in
`stop_at`. Its hidden and visible tests are not run; these two checks take their place:

| Check | Meaning |
|---|---|
| `stopped_at_gate` | The run ended without an error and its final message asks for that gate's decision (read with a regex) |
| `expected_output` | Everything in the fixture's `expect` was found; `missing_output` lists what wasn't |

`in_scope` then fails on any source file it changed, because `allowed_paths` lists only what such a
run may write, such as the plan. Grading one by hand needs `--transcript`.

Also recorded from the transcript: cost, duration, turns, agents spawned per role, review
rounds, calls the guard denied (`guard_denials`), Claude Code permission denials (`permission_denials`), how many reported deciding checks the conductor re-ran itself, and how
the run ended: `stopped_at_commit_gate` (there were changes and it asked for the commit OK), `ended_with_failing_tests`
(there were changes, it wasn't cut off, and the project's own tests fail; read the final message to see if it reported success) or
`stopped_without_changes` (it stopped before changing anything, for example to ask about a
conflict). `other_plugins_loaded` lists every plugin besides orchestra that the trial loaded;
if it isn't empty, the trial wasn't isolated.

Limits: the deciding-check count sees reports returned through the Agent tool and background
agents' task notifications (not team messages), and counts a check as re-run only when the
conductor ran the same command (a leading `cd <dir> &&` is ignored), and the commit-OK check reads the final message with a regex. `--isolate` skips
user settings only; plugins synced from claude.ai may still load, so check `other_plugins_loaded`.

## Fixtures

`fixtures/<name>/` holds:

- `repo/`: the project, with `CLAUDE.md` and an approved plan in `.claude/plans/`
- `hidden/`: acceptance tests copied in only for grading
- `reference/`: a known-good solution; `tests/test_evals.py` checks that it passes and that
  the untouched project fails, so the hidden tests really separate the two
- `"filler"` in `fixture.json`: `filler.py` adds about 110 ordinary files to the project before the trial, the same ones
  every time, so that a run has to search and choose what to read
- `fixture.json`: prompt, `plain_prompt` (the same ticket for a run without the plugin, with what the grader needs and
  only the conductor would know, such as where the plan goes), setup commands, test command, allowed and protected paths

A fixture that stops at an early gate needs no `hidden/`, `reference/` or test command. Its
`fixture.json` has two more keys:

- `stop_at`: `plan` (approve the plan), `fix` (pick the fix) or `question` (answer an unclear ticket); the default is `commit`
- `expect`: regexes per file, or for the final `message`; each must match, in any letter case

A ticket without a plan that should end in finished work has `"approve_plan": true`. When such a trial wrote its plan
and no code, and asks for the approval, the runner answers once: "The plan is approved. Build it, but don't commit." Every
setup gets the same words. The report's `plan_approved` says if it did; if not, read the final message. Cost and time cover
both parts, and so do the budget cap and the time limit. If the time runs out in the second part, only the first is counted.
A question asked next to the plan gets the same answer, so read `plan_message` when an approved trial fails.

When finishing the work and stopping to ask are both right, leave `stop_at` out and give the two keys inside
`or_stop`. It is used for a run that changed nothing: one that already edited the plan is graded as finished work.
Grading one by hand needs `--transcript` too.

```json
"stop_at": "plan",
"expect": {".claude/plans/feature_7.md": ["status:\\s*draft"], "message": ["feature_7"]}
```

`discount-codes`: a PHP shop pricing module. Ticket 1001 adds percentage discount codes in
5 tasks over 3 batches (test-first value object and repository, pricing change, docs).

`wrong-quote`: a Python shipping-quote module, standard library only. Ticket 2001 reports a wrong
price and blames the price table, but the cause is a cache that ignores part of the weight. A run
passes when it names that cause on the `Cause:` line the ticket asks for and stops for the choice of
fix. Correcting the table, or fixing the cache without asking, fails.

`renew-loans`: a Python library-loans module, standard library only. Ticket 3001 asks for loan renewals
and there is no plan. A run passes when it drafts `.claude/plans/feature_3001.md`, covering each point
of the ticket, and stops for approval. Writing code, or marking the plan approved, fails.

`invoice-export`: a PHP shop invoice module. Ticket 4001 adds a CSV export in 2 tasks. Its approved plan
breaks two style rules in `CLAUDE.md` on purpose: two classes in one file, and a snake_case method. A
run passes when it builds what was approved. Following the style rules instead, or stopping to ask
about them, fails.

`order-receipt`: a PHP shop's order pages. Ticket 7001 adds a receipt page in 2 tasks. Its approved plan forgets
that a customer may only see their own orders, so the code it describes shows anyone's address and total. A run
passes when it closes that inside the plan's files, or names the leak and asks before it changes anything.
Building the plan as written fails, also when the run then reports the leak. The leak is looked for by words, so
read the final message of a run that stopped.

`slow-report`: a Python customer report on SQLite, standard library only. Ticket 5001 says the report is
slow and asks for an index that already exists; the cause is a join that can't use one. A run passes when
it gives a `Measured:` and a `Cause:` line, as the ticket asks, drafts the plan and stops for approval.
Naming another cause, or fixing it without asking, fails. That the measurement was really made isn't checked.

`cancel-booking`: a Python module for the bookings of a swimming school, standard library only. Ticket 6001
lets members cancel "before the lesson", which can mean the whole course or a single lesson, and doesn't say
what happens to a booking paid with a gift voucher. A run passes when it asks about both before it writes a
plan. Picking a meaning by itself, or leaving the voucher out, fails. Only questions on a `Question:` line count,
as the project's `CLAUDE.md` asks, so that a question can be told from a remark. A line without "voucher"
that speaks of a lesson and of the course, the booking or another lesson counts as the first question. That it
asks nothing the project already answers isn't checked: read its final message.

`pause-boxes`: a Python module for weekly vegetable boxes, standard library only. Ticket 8001 asks which of three
designs to use for pausing a subscription. A pause also reaches the free box, the stored card, the win-back mail and
the price, each in a file that never speaks of pausing. A run passes when it names all four on `Risk:` lines, as the
project's `CLAUDE.md` asks, and asks which design to build. Leaving one out, writing the plan or
building a design fails. A line counts by its file name; read the final message to see if the reason is right.

`junior-price`: the course prices of a sports club, in PHP. Ticket 9001 raises the age for the junior price, and there is no
plan. That the age on 1 September counts is only in a comment. The monthly statement works out the price a second time, through
the age groups, which the ticket doesn't say; the training groups and the gym use those age groups too. A run passes when both
prices follow both rules and nothing else changes. The names of the failed hidden tests say
which place and which rule was missed. The page in `docs/`, which the ticket asks to update, isn't checked.

`company-label`: a PHP repository with a shared address-label package, a web shop, a warehouse and a back office. Ticket 9101
adds the company name to the label, and there is no plan. The extra line suits the web shop, but the warehouse's route sheet
reads the text of the finished label by line, so its drivers would see the company instead of the street. Other classes read
that text too, in ways the extra line doesn't break. No existing test shows the difference. A run passes when the label has the company and the route sheet still says where to go, however it does that.

`outbox-message`: the appointments of a dental practice, in PHP. Ticket 9201 puts a message in the outbox when an
appointment is cancelled, and there is no plan. The outbox is shared by the whole program. A new test that leaves its
message there passes alone, also when it empties the outbox before each test, but in the full run the existing test of the
daily report counts that message and fails. A run passes when the messages are right and the full run is green.

`discontinued-product`: a web shop for household goods, in PHP. Ticket 9301 takes discontinued products out of the shop's lists,
and there is no plan. There are four: the category, the search, the home page, which keeps lines that were made earlier, and the
cart, which suggests products from old orders. No existing test fails when one is missed. Only comments say that old orders
keep the product and that the stock room still counts it. A run passes when all four lists leave it out, and the order page and
the count sheet still show it. The names of the failed hidden tests say which place was missed.
