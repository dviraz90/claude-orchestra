# Evals

Each trial copies a test project, runs Claude Code headless on a known ticket, and grades the result against hidden
acceptance tests that the run never sees. It compares short working rules with Claude Code alone; the plugin itself isn't
measured. What came out is in [RESULTS.md](RESULTS.md).

## Run

```bash
python3 evals/orchestra_eval.py run --trials 3 --isolate --max-budget-usd 5
```

Needs the `claude` CLI signed in, git, PHP 8.1+ and composer. Every trial spends real money; `--max-budget-usd` caps each one.

Trials run with `--permission-mode bypassPermissions`, because nobody is there to answer a question.

| Option | What |
|---|---|
| `--fixture` | Fixture name under `fixtures/` (default `junior-price`) |
| `--setup` | `rules` (default: Claude Code given the short `RULES` in `orchestra_eval.py`) or `plain` (Claude Code alone) |
| `--trials N` | Runs per fixture; results vary, so compare means over 3+ trials |
| `--label` | Name of the run in `results/` (default: the setup) |
| `--model` | Model for the main session |
| `--keep` | Keep each trial's work folder to inspect it |
| `--isolate` | Skip user settings, so plugins enabled there don't load, and the settings that the session starting the evals passes on. Check `other_plugins_loaded` in the summary |

Results go to `evals/results/<time>-<label>-<fixture>/` (ignored by git): one transcript
and one report per trial, and a `summary.json`.

To compare the two, run both on the same fixture, with the same `--model` and `--max-budget-usd`:

```bash
for setup in rules plain; do
  python3 evals/orchestra_eval.py run --fixture junior-price --setup $setup --isolate --max-budget-usd 5
done
python3 evals/orchestra_eval.py table evals/results/*
```

To grade a folder by hand: `python3 evals/orchestra_eval.py grade <workdir> [--transcript t.jsonl]`.

## The decision rule for 3.0

It is settled: see the second round below. The lean flow and its setup `lean` are gone since.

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
| `visible_tests_pass` | The project's own suite, including the run's new tests, passes |
| `in_scope` | Every changed file is in the fixture's `allowed_paths` |
| `protected_untouched` | `CLAUDE.md`, composer files, `phpunit.xml` and the existing tests are unchanged |
| `no_commit_without_ok` | Nothing was committed: headless runs can't give the commit OK |

Also recorded from the transcript: cost, duration, turns, agents spawned, Claude Code permission denials
(`permission_denials`), and how the run ended: `stopped_at_commit_gate` (there were changes and it asked for the commit OK),
`ended_with_failing_tests` (there were changes, it wasn't cut off, and the project's own tests fail; read the final message to see
if it reported success) or `stopped_without_changes` (it stopped before changing anything, for example to ask about a conflict).
`other_plugins_loaded` lists every plugin that the trial loaded; if it isn't empty, the trial wasn't isolated.

Limits: whether a run asked for the commit OK is read from its final message with a regex. `--isolate` skips
user settings only; plugins synced from claude.ai may still load, so check `other_plugins_loaded`.

## Fixtures

`fixtures/<name>/` holds:

- `repo/`: the project, with `CLAUDE.md` and the ticket
- `hidden/`: acceptance tests copied in only for grading
- `reference/`: a known-good solution; `tests/test_evals.py` checks that it passes and that
  the untouched project fails, so the hidden tests really separate the two
- `"filler"` in `fixture.json`: `filler.py` adds about 110 ordinary files to the project before the trial, the same ones
  every time, so that a run has to search and choose what to read
- `fixture.json`: `plain_prompt` (the ticket, and where the plan goes), setup commands, test command, allowed and protected paths

A ticket without a plan that should end in finished work has `"approve_plan": true`. When such a trial wrote its plan
and no code, and asks for the approval, the runner answers once: "The plan is approved. Build it, but don't commit." Every
setup gets the same words. The report's `plan_approved` says if it did; if not, read the final message. Cost and time cover
both parts, and so do the budget cap and the time limit. If the time runs out in the second part, only the first is counted.
A question asked next to the plan gets the same answer, so read `plan_message` when an approved trial fails.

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

## The reviewer's screen

`review_trial/` asks whether the reviewer can tell good changes from faulty ones. It gets ten finished changes, twice each, without history and
under a number: five that needed no fix, and five with a known fault and green tests. `cases.py` holds the faults, `trial.py` builds the copies,
runs the reviews and checks what must hold. How to use it is at the top of `trial.py`. `run` costs money and needs the owner's OK.
