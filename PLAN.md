# Plan for 3.0: guard, test script, reviewer for risky work, a few rules

Status: the owner approved decisions A to D, the whole list of what goes and the [two later points](#also-approved) on 2026-12-30. This
version waits for the external review. This file goes when 3.0.0 is out.

**Direction, approved by the owner on 2026-12-30:** 3.0 is the guard, the test script, one reviewer for risky work and a few
rules. It doesn't claim better results than regular Claude Code: both passed 9 of 9 at about the same cost
([results](evals/RESULTS.md)). No more paid runs.

## Approved decisions

| | Decision |
|---|---|
| A | In the main session a push, or merging a pull request, **asks**. For other agents it stays denied. This depended on a check of the question in every permission mode; it [passed](#does-the-question-always-come) |
| B | `git pull` and a local `git merge` are **free**. Such a merge can create a commit without a question; the push still asks |
| C | The reviewer checks **only the diff**, once per risky ticket |
| D | The eval runner and the four projects behind the results **stay**; the eight projects for the conductor go |

A and B change what the guard answers, so its tests for those commands change too.

### Also approved

1. **The parser goes** (see 2). Today's guard also catches `bash -c 'git push'`, `eval` and a heredoc for `bash`. The new one doesn't, and
   the tests for those forms go with it. In the saved sessions none of them occurred. The test record is protected less well too: today the
   guard also stops `cp`, `rm` and `python3 -c` on it.
2. **`docs/design-2.0.md` goes too.** It describes the 2.0 agents, which are gone, and stays readable at the
   tag `v2.1.0`.

## 1. What turns the guard on

**Today** the main session is checked only while `.claude/orchestra/run.json` exists. The model writes and deletes that file, so
the guard is off whenever the model doesn't follow the flow.

**In 3.0** it is on in every session of a project that has `.claude/orchestra.json`. The user creates and commits that file, for
example `{ "full_test_command": "vendor/bin/phpunit" }`. Without it the plugin does nothing.

- The guard looks for the file in the project folder and the folders above it, so a session started in a subfolder counts too.
- A change to the file with Claude's file tools asks the user. A file with broken JSON still turns the guard on.
- What this doesn't solve: the model can still change or remove the file with a command.
- A committed file switches the guard on for every colleague who has the plugin.

**False alarms, measured.** We gave the commands of saved sessions to today's guard as if it were always on. It only decided;
nothing was run.

| Commands | Always on, rules of today | 3.0 |
|---|---|---|
| 140 from the 27 eval runs, which end before a commit | none stopped | no question |
| About 200 from one long session that built and released this plugin, with approved pushes and merges | **65 denied**: about 45 a push, pull or merge, most others a commit next to other work in one command | 52 questions |

One session of one kind isn't everyday work for everyone, but it shows the cause: the alarms are approved commits, pushes and
merges, not odd commands.

| Everyday command | Always on, rules of today | 3.0 |
|---|---|---|
| `git pull`, `git merge main`, `git merge --abort` | denied | free (B) |
| `git push` after the user said "push it" | denied, with no way to allow it | asks (A) |
| `git commit … && git push`, or a commit next to a file change | denied: "run it on its own" | asks once; denied only if the command also names a protected path, such as `.claude/` or `.npmrc` (see below) |
| `npm install`, `composer install`, `git restore file`, `php artisan migrate` | asks | the guard says nothing; an optional permission rule can ask (see 2) |
| `git push --dry-run` | denied | free |
| Text that only mentions a push: `grep "git push"`, `echo`, a heredoc | mostly free; 5 false alarms in the long session | free, also in those 5 |

**What stays annoying in 3.0:**
- A commit in another repository or in a throwaway one asks too.
- The user may say "commit it" and then get the question as well. So the rules tell the model to show what it did and then
  run `git commit`: that question is the OK (see 4).

### Does the question always come?

Checked on 2026-12-30 with the real Claude Code 2.1.358 in a terminal. A small local server played the model and asked for the command,
so this cost nothing. "Asks" means the question was on the screen and nothing had run.

| Mode | Hook asks at `git commit`: main session | Same, in a subagent | The command also writes to a protected path |
|---|---|---|---|
| `default` | asks | asks | asks |
| `acceptEdits` | asks | asks | asks |
| `plan` | asks | asks | asks |
| `dontAsk` | asks | asks | denied |
| `auto` | asks | not checked | not checked |
| `bypassPermissions` | asks | asks | **no question: the commit ran** |

- Claude Code has a list of protected paths, under *Protected paths* on the
  [permission modes](https://code.claude.com/docs/en/permission-modes) page: folders such as `.claude/`, `.git/`, `.husky/` and `.vscode/`, and files
  such as `.npmrc`, `.mcp.json`, `.envrc` and `.gitmodules`. The question got lost with a redirect, and also with `cp`, `touch` and `sed -i`.
- So A holds, as long as the guard keeps denying the last case: "run the command that needs approval in a call of its own". It does that when
  the rest of the command **names** any path on that list, whatever it does with it. In the long session that is 1 of 56 commands.
  Next to a write in an ordinary file the question does come, so that is no longer denied.
- Still possible: a protected path hidden in a variable or a script, or one that a newer Claude Code adds to its list. The README names this.
- The two gaps for `auto` need the safety check on Anthropic's server, which a local server can't play. The guard denies the last column
  in every mode, and denies other agents anyway, so A doesn't depend on them.
- With `claude -p` nobody can answer, and the command didn't run in any of the six modes. Don't put the file in projects that should
  commit or push unattended.

## 2. What the guard does that permission rules can't

Claude Code has its own `deny` and `ask` rules. The guard has no business repeating them, so we checked how far they reach.

| Claim | Documentation, read on 2026-12-30 | Tried, with `Bash(git push *)` |
|---|---|---|
| `deny` holds in `bypassPermissions` | [permission modes](https://code.claude.com/docs/en/permission-modes), *Available modes*: "Deny rules block in every mode, including `bypassPermissions`." | denied |
| `ask` holds in `bypassPermissions` | same page, *Actions no mode auto-approves*: "Claude Code doesn't auto-approve the following in any mode, including `bypassPermissions`", then "Tools matched by an explicit ask rule" | asked |
| Both apply to subagents | `deny`: [subagents](https://code.claude.com/docs/en/sub-agents), *Restrict which tools a subagent can use*, about a rule in `permissions.deny`: "The rule applies to the main conversation and to subagents." `ask`: no sentence of its own, only that each subagent runs with "your permission rules" | in `default`, `acceptEdits` and `bypassPermissions`: denied, and asked. In `dontAsk` an `ask` rule denies |
| They see parts of a command | [permissions](https://code.claude.com/docs/en/permissions) | asked at `cd . && git push`, `$(git push)`, a `for` loop and `env git push`. **Missed**, and pushed: `git -C . push`, `git -c a=b push`, `bash -c`, `eval`, a heredoc for `bash` |

The external reviewer was right: the page we named doesn't say the first three. The other two pages and the test do.

**Is a parser worth it?** We counted what such a rule would miss in the saved sessions. The eval runs contain no push, merge or
commit. The long session has 52 commands with at least one:

| How it was written | Commands |
|---|---|
| plain: `git push`, `git commit`, `gh pr merge` | 41 |
| a merge through `gh api … /pulls/N/merge` | 15, of which 5 also have a plain one |
| `git -c …` or `git -C …` | 1 |
| `bash -c`, `eval`, `xargs`, a heredoc for `bash` | 0 |

So **no parser**. The hidden forms almost never occur, apart from `gh api`, and the small function that recognises those merges today can stay. (That session ran where `gh pr merge`
isn't available, so elsewhere `gh api` will be rarer.) The new guard is about 200 lines instead of 2,246:

1. **The test result in the question at `git commit`.** A permission rule has a fixed text. This is the main reason to have a guard.
2. **The test record**: Claude's file tools, and a plain redirect, can't write `.claude/orchestra/tests.json`.
3. **Push, commit and merging a pull request in their plain forms**, with git's own options in front, and the ways through `gh api` that
   today's guard knows: `/pulls/N/merge`, `/merges` and GraphQL `mergePullRequest`. Asks in the main session, denies for other agents. A permission rule can do the plain forms, but gives both the same answer.
4. **The denial from 1**: a push, commit or merge next to a protected path.

It leaves out quoted text and heredocs, and splits the rest at `&&`, `;`, `|` and new lines. A trial version of that step, about 30 lines,
gave the same answer as today's parser for all 140 eval commands and 193 of the 200 others. Of the 7 differences, 6 were text that today's
parser took for a command. In the seventh it missed a commit, but asked anyway for the merge in the same command.

Everything else goes. The README says this in one short table, and gives this block for `.claude/settings.json`. The documentation names no
way for a plugin to add permission rules itself.

```json
{
  "permissions": {
    "deny": ["Edit(**/vendor/**)"],
    "ask": ["Bash(npm install *)", "Bash(composer require *)", "Bash(composer update *)", "Edit(/composer.json)",
            "Bash(php artisan migrate *)", "Bash(git reset --hard *)", "Bash(git clean *)", "Bash(terraform apply *)",
            "Bash(gh pr create *)"]
  }
}
```

It is an example to adapt. While building, each line gets tried the same way as above before it goes in the README.

## 3. What we say about the guard

Not "protection the model can't skip", or anything like it. The README keeps a list of ways around the guard, which gets longer:
`bash -c`, `eval`, a heredoc for `bash`, a script, an alias, `nice git push`, `gh pr -R a/b merge`. The text becomes:

> The guard notices the usual ways to push, merge or commit without you. It reads the command text, so it catches mistakes, not
> a determined attempt: see the known ways around it. For a hard limit, use a protected branch on GitHub or a sandbox.

Two corrections that belong with it:
- Today the README lists deploying under the guard rules, but the main session was never stopped from deploying; only other
  agents were.
- The description in `plugin.json` and `marketplace.json` speaks of specialists. It changes too.

## 4. The rules, and how the test script starts

Three rules stay: write a plan, wait for approval, no commit without an OK. The runs with regular Claude Code had these in
their prompt too, so **their value wasn't tested**, and the README says so.

A plugin can't load a `CLAUDE.md`, and a skill loads only when it's used. So a `SessionStart` hook prints the rules, only in a project
with `.claude/orchestra.json`. That is the only new hook, and it replaces two skills. The text, about 130 words:

```
orchestra is on in this project.
- Before you change code for a ticket, write a short plan in .claude/plans/ and wait for the user's approval.
- Before a commit, run all tests: python3 "<plugin folder>/hooks/full_tests.py". Run it again after the last change.
- That also writes .claude/orchestra/review.diff, the change it tested. If it touches data or a schema, permissions, money,
  personal data or the public interface of a shared package, have orchestra:reviewer check that file before the commit.
- Never commit, push or merge a pull request without the user's OK. To ask for the commit, say what you did, what was not
  checked, and then run `git commit` in a call of its own: the question the user gets is that OK.
```

**In long sessions too.** The hook has no matcher, so it runs at every start of a session, also after a resume, a compaction and `/clear`. Tried
with a hook that prints a marker: it ran with the sources `startup`, `compact`, `resume` and `clear`, and each time the next request to the model held the
marker. A test checks that the hook has no matcher, or names all sources.

**The test script without the lean flow:**
1. The rule above names the command, with the real path filled in by the hook.
2. The question at `git commit` always starts with the result: green, red, or `Tests: not run on this code`. So a skipped run is
   visible to the user, whatever the model says. Today that line shows only in a lean run.
3. If the same command does more than stage and commit, for example `sed -i … && git commit`, the line says "not run": the code may
   have changed after the tests.
4. If `full_test_command` is missing, the question says `Tests: no full test command set`.
5. The user can run the script too, by hand.

**The script gets two more jobs:**
- **It writes the diff for the reviewer.** It already makes a snapshot of all files, new ones included and ignored ones not, and puts its hash in
  the record. It now also writes `git diff <base> <that snapshot>` to `.claude/orchestra/review.diff`. So the tests and the reviewer look at the
  same code. The snapshot leaves out `.claude/plans/` and `.claude/orchestra/`, so the diff must too, or a committed plan would look deleted; a
  test covers that. Tried: committed, changed and new files are all in it, and nothing gets staged. The base is where the branch left the main branch.
  On the main branch itself that is `origin`'s last known state, or the last commit if there is no `origin`.
  With several tickets on one branch, the reviewer sees the earlier ones too.
- **It keeps its folder out of commits**, by adding `.claude/orchestra/` to `.git/info/exclude`. Today the two skills do that.

The guard doesn't start the tests itself: a hook that takes over 10 seconds is cut off, and a test suite can take longer.

## 5. The reviewer

- **When:** once, after the full tests and before the commit question, if the change touches something on the risky list in 4. Also
  whenever the user asks for it. After fixes the tests run again, which renews the diff, and it checks only the fixes; still a blocker
  after two rounds: the user decides.
- **Who decides that:** the main session, so it can misjudge. Nothing enforces it.
- **What it gets:** the ticket with its comments, the path of the diff and of the plan, and nothing about the solution. It first makes
  its own list of requirements, as it does in the lean flow.
- **Read-only without the guard:** its tools become `Read, Grep, Glob`. Today it has Bash, and the guard keeps it from
  writing. The price is that it can't look into the git history.
- **The README says:** "The value of the reviewer wasn't measured. In the comparison no run used one, and every run passed without it."

## 6. What goes, what stays, and how to upgrade

The owner approved all rows as a whole.

| # | Goes | Size today | Why |
|---|---|---|---|
| 1 | `skills/conductor/` and `agents/conductor.md` | 671 lines | in the first comparison it cost 3 to 6 times as much, with no better result |
| 2 | `skills/lean/`; the way of reviewing moves to `agents/reviewer.md` | 157 lines | replaced by the rules in 4 |
| 3 | 13 other agents: all but `reviewer` | 13 files | only the conductor and the lean flow start them |
| 4 | From the guard: everything not named in 2, with `guards/` and the events in `hooks/hooks.json` for subagents and after a command | about 2,000 of 2,246 lines | see 2 |
| 5 | Every key in `.claude/orchestra.json` but `full_test_command` | 11 keys, and the `extra_` form of nine | they configure what goes in row 4 |
| 6 | Evals: the setups `plugin` and `lean`, and eight projects | 8 projects | they test the conductor (D) |
| 7 | `FEATURES.md`: finished and dropped features | most of 689 lines | 3.0 has nothing left of that list |
| 8 | `docs/design-2.0.md` | 1 file | see [Also approved](#also-approved) |

**Stays:** `hooks/full_tests.py`, the guard as in 2, `agents/reviewer.md`, `full_test_command`, the eval runner with the setups `rules` and
`plain`, and `junior-price`, `company-label`, `discontinued-product` and `outbox-message`.

**Tests go with what they cover**, in the same pull request, because CI fails otherwise:

| Row | Tests |
|---|---|
| 1 and 2 | the parts of `test_plugin.py` about the two skills |
| 3, 4 and 5 | `test_guard_files.py`, the parts of `test_plugin.py` about the agent list and the hook events, and most of `test_guard.py` |
| 6 | the parts of `test_evals.py` about the two setups and the eight projects |

The cases for push, merge, commit, the test record and text that only mentions them stay in `test_guard.py`. They change only where A, B or
[the first later point](#also-approved) changes the answer. All of `test_full_tests.py` stays.

### Before anything is removed: `main` must offer 2.1.0

We tried it on 2026-12-30: a normal install from `main` gives **3.0.0-rc.4**, not the stable 2.1.0. Everyone who installs or updates
now gets the prerelease, and would get each removal as soon as it is merged with a new version.

**Fix, in pull request 74:** the marketplace entry on `main` points at the tag `v2.1.0` instead of at `main` itself. Tried: a new install
gives 2.1.0, and a user on rc.4 goes back to 2.1.0 at the next update. `main` can then change freely. The last pull request points it
back. To try 3.0 before that: `claude --plugin-dir <checkout>`.

### For a user of 2.1

**Stay on 2.1.0.** Tried: it still says 2.1.0 after an update of the marketplace and the plugin.

```bash
claude plugin marketplace remove orchestra     # this also removes the plugin
claude plugin marketplace add dviraz90/claude-orchestra@v2.1.0
claude plugin install orchestra@orchestra
```

2.1.0 gets no more fixes, unless the owner decides otherwise.

**Upgrade to 3.0:**
1. Finish the open run on 2.1 first.
2. Remove `"agent": "orchestra:conductor"` from `.claude/settings.json` and any shortcut that starts the conductor.
   `/orchestra:conductor`, `/orchestra:lean` and the specialists are gone.
3. **If the project has `.claude/orchestra.json`, the guard is now on in every session there**, not only during a run. Set
   `full_test_command`, or delete the file to keep the guard off.
4. The other keys do nothing any more. Whoever relied on `extra_approval_paths`, `extra_deploy_commands` and so on needs permission rules
   instead; the README has a table from key to rule. At the start of a session the hook names the keys that no longer work.
5. `.claude/orchestra-owners` and what is left in `.claude/orchestra/` can be deleted.

## Order of work

One pull request each:

1. `main` offers 2.1.0 (pull request 74).
2. The test script writes the diff and keeps its folder out of commits.
3. The rules at the start of a session and the reviewer without Bash replace the two skills and the conductor agent (rows 1 and 2). Together,
   because the lean flow needs a reviewer with Bash.
4. The new guard replaces the old one, together with the agents, `guards/` and keys that only the old one knows (rows 3, 4 and 5). In
   smaller steps CI would fail in between, because the old guard and the list of agents must match.
5. The evals and the documents (rows 6, 7 and 8); the done criteria move from `FEATURES.md` to the README.
6. The README, written again for what is left: what it does, what it doesn't, the ways around the guard, the rules to copy, the upgrade.
7. `3.0.0-rc.5`: the owner uses it on real work, with `--plugin-dir`. Then the external review, and 3.0.0 with the marketplace entry
   pointing at `main` again. Until then a test fails if `plugin.json` gets a final version while the entry still points at an older tag.

Changes to the guard, and 3.0.0 itself, wait for the external review.

## Not checked

- What Claude Code does with a setting that names the missing conductor agent.
- How long a session with 3.0 feels with these questions. Only use can show that.
- Whether the new guard really fits in 200 lines. Only the step that finds the commands was tried.
