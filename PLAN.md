# Plan for 3.0: guard, test script, reviewer for risky work, a few rules

Status: draft, waiting for the external review and the owner's approval. Nothing here is built, and nothing is deleted
before the owner approves its row in [What goes](#6-what-goes-what-stays-and-how-to-upgrade). This file goes when 3.0.0 is out.

**Direction, approved by the owner on 2026-12-30:** 3.0 is the guard, the test script, one reviewer for risky work and a few
rules. It doesn't claim better results than regular Claude Code: both passed 9 of 9 at about the same cost
([results](evals/RESULTS.md)). No more paid runs.

## Decisions for the owner

| | Question | Recommendation |
|---|---|---|
| A | Is a push or a merge of a pull request denied, or does it ask? | In the main session it **asks**; for every other agent it stays denied. In a real session with approved pushes, denying stopped a third of all commands (see 1) |
| B | `git pull` and a local `git merge` are denied today. Keep that? | **Free.** Nothing leaves the machine, git can undo it, and the push still asks |
| C | Does the reviewer check only the diff, or the plan too? | **Only the diff.** One review per risky ticket keeps the cost low. This changes the lean flow, where risky plans were reviewed too |
| D | Do the evals stay? | **Partly:** the runner and the four projects behind the results stay, so that anyone can repeat them; the eight projects for the conductor go |

A and B loosen rules that exist today, so their tests change with them. That needs an explicit OK.

## 1. What turns the guard on

**Today** the main session is checked only while `.claude/orchestra/run.json` exists. The model writes and deletes that file, so
the guard is off whenever the model doesn't follow the flow.

**In 3.0** it is on in every session of a project that has `.claude/orchestra.json`. The user creates and commits that file, for
example `{ "full_test_command": "vendor/bin/phpunit" }`. Without it the plugin does nothing.

- The guard looks for the file in the project folder and the folders above it, so a session started in a subfolder counts too.
- A change to the file, or deleting it, asks the user. A file with broken JSON still turns the guard on.
- What this doesn't solve: the model can still remove the file in a way the guard doesn't see, such as `python3 -c`.
- A committed file switches the guard on for every colleague who has the plugin.

**False alarms, measured.** We gave the commands of saved sessions to today's guard as if it were always on. It only decided;
nothing was run.

| Commands | Always on, rules of today | With A and B |
|---|---|---|
| 140 from the 27 eval runs, which end before a commit | none stopped | no question |
| 173 from one long session that built and released this plugin, with approved pushes and merges | **57 denied**: about 40 a push or merge, the rest mostly a commit next to other work in one command | about 50 questions, no denials for these |

One session of one kind isn't everyday work for everyone, but it shows the cause: the alarms are approved commits, pushes and
merges, not odd commands.

| Everyday command | Always on, rules of today | 3.0 |
|---|---|---|
| `git pull`, `git merge main`, `git merge --abort` | denied | free (B) |
| `git push` after the user said "push it" | denied, with no way to allow it | asks (A) |
| `git commit … && git push`, or a commit next to a file change | denied: "run it on its own" | asks once; denied only if the command also writes in `.claude/`, `.git/` or another folder where Claude Code may drop the question |
| `npm install`, `composer install`, `git restore file`, `php artisan migrate` | asks | the guard says nothing; an optional permission rule can ask (see 2) |
| `git push --dry-run` | denied | free |
| Text that only mentions a push: `grep "git push"`, `echo`, a heredoc for `cat` | free | free |

**What stays annoying in 3.0:**
- A commit in another repository or in a throwaway one, for example by a test script typed as a command, asks too.
- The user may say "commit it" and then get the question as well. So the rules tell the model to show what it did and then
  run `git commit`: that question is the OK (see 4).
- Where nobody can answer (`claude -p`, a scheduled run), a question means no. Don't put the file in projects that
  should commit or push unattended.

## 2. What the guard does that permission rules can't

Claude Code has its own `deny` and `ask` rules. By [its documentation](https://code.claude.com/docs/en/permissions), read on
2026-12-30, they also apply to subagents and in `bypassPermissions` mode, and they see each part of `a && b`, loops and `$( )`.
So the guard has no business repeating them.

| Need | Permission rules | Guard in 3.0 |
|---|---|---|
| Show at the commit question if the full tests passed on exactly this code | can't: a rule has a fixed answer | **keeps** |
| See a push, merge or commit written another way: `git -C dir push`, `bash -c 'git push'`, a heredoc for `bash` | can't: the documentation says these don't match `Bash(git push *)` | **keeps** |
| Tell a merge through `gh api` or GraphQL from a read | hardly: the documentation calls rules on arguments fragile | **keeps** |
| Say no to other agents but ask in the main session | can't for one command: a rule in settings applies to both | **keeps**, for push, merge and commit |
| Keep the test record from being written by anything but the script | partly: `Edit` rules cover Claude's file tools and some commands | **keeps** |
| Dependencies, migrations, deploying, `git reset --hard`, `vendor/`, `.env`, `gh pr create` | can | **goes**; the README gets rules to copy |

For push, merge and commit the guard also handles the plain form, because one place should decide. Everything else about specialists,
owner labels, claims, scores, registration, the test lock, containers and SQL goes, because the agents it was for go.

The README says this in one short table, and gives this block for `.claude/settings.json`. A plugin can't add permission
rules itself; the documentation names no way to do it.

```json
{
  "permissions": {
    "deny": ["Edit(/vendor/**)"],
    "ask": ["Bash(npm install *)", "Bash(composer require *)", "Bash(composer update *)", "Edit(/composer.json)",
            "Bash(php artisan migrate *)", "Bash(git reset --hard *)", "Bash(git clean *)", "Bash(terraform apply *)",
            "Bash(gh pr create *)"]
  }
}
```

It is an example to adapt. While building, each line gets tried by hand before it goes in the README.

## 3. What we say about the guard

Not "protection the model can't skip", or anything like it. The README keeps its list of ways around the guard. The text becomes:

> The guard stops the usual ways to push, merge or commit without you. It reads the command text, so it catches mistakes, not
> a determined attempt: see the known ways around it. For a hard limit, use a protected branch on GitHub or a sandbox.

Two corrections that belong with it:
- Today the README lists deploying under the guard rules, but the main session was never stopped from deploying; only other
  agents were.
- The description in `plugin.json` and `marketplace.json` speaks of 12 specialists. It changes too.

## 4. The rules, and how the test script starts

Three rules stay: write a plan, wait for approval, no commit without an OK. The runs with regular Claude Code had these in
their prompt too, so **their value wasn't tested**, and the README says so.

A plugin can't load a `CLAUDE.md`, and a skill loads only when it's used. So a `SessionStart` hook prints the rules, only in a project
with `.claude/orchestra.json`. That is the only new hook, and it replaces two skills. The text, about 130 words:

```
orchestra is on in this project.
- Before you change code for a ticket, write a short plan in .claude/plans/ and wait for the user's approval.
- Before a commit, run all tests: python3 "<plugin folder>/hooks/full_tests.py". Run it again after the last change.
- If the change touches data or a schema, permissions, money, personal data or the public interface of a shared package,
  save it with `git diff <base> > .claude/orchestra/review.diff`, new files included, and have orchestra:reviewer check it first.
- Never commit, push or merge without the user's OK. To ask for the commit, say what you did, what was not checked, and
  then run `git commit` in a call of its own: the question the user gets is that OK.
```

**The test script without the lean flow:**
1. The rule above names the command, with the real path filled in by the hook.
2. The question at `git commit` always starts with the result: green, red, or `Tests: not run on this code`. So a skipped run is
   visible to the user, whatever the model says. Today that line shows only in a lean run.
3. If `full_test_command` is missing, the question says `Tests: no full test command set`.
4. The user can run the script too, by hand.

The guard doesn't start the tests itself: a hook that takes over 10 seconds is cut off, and a test suite can take longer.

## 5. The reviewer

- **When:** once, after the full tests and before the commit question, if the change touches something on the risky list in 4. Also
  whenever the user asks for it. After fixes it checks only those; still a blocker after two rounds: the user decides.
- **Who decides that:** the main session, so it can misjudge. Nothing enforces it.
- **What it gets:** the ticket with its comments, the path of the diff and of the plan, and nothing about the solution. It first makes
  its own list of requirements, as it does in the lean flow.
- **Read-only without the guard:** its tools become `Read, Grep, Glob`. Today it has Bash, and the guard keeps it from
  writing. Without Bash that part of the guard can go. The price is that it can't look into the git history.
- **The README says:** "The value of the reviewer wasn't measured. In the comparison no run used one, and every run passed without it."

## 6. What goes, what stays, and how to upgrade

Each row is one pull request, and needs its own OK from the owner.

| # | Goes | Size today | Why |
|---|---|---|---|
| 1 | `skills/conductor/` and `agents/conductor.md` | 671 lines | in the first comparison it cost 3 to 6 times as much, with no better result |
| 2 | `skills/lean/`; the way of reviewing moves to `agents/reviewer.md` | 157 lines | replaced by the rules in 4 |
| 3 | 13 other agents: all but `reviewer` | 13 files | only the conductor and the lean flow start them |
| 4 | From the guard: roles, `guards/`, owner labels, claims, registration, stopped agents, scores, setups, spawn log, test lock, deciding check, containers, SQL, and the rules that permission rules can do | most of 2,246 lines | see 2 |
| 5 | Every key in `.claude/orchestra.json` but `full_test_command` | 11 keys, and the `extra_` form of nine | they configure what goes in row 4 |
| 6 | Evals: the setups `plugin` and `lean`, and eight projects | 8 projects | they test the conductor (D) |
| 7 | `FEATURES.md`: finished and dropped features | most of 689 lines | 3.0 has nothing left of that list |

**Stays:** `hooks/full_tests.py` with its tests, the part of the guard named in 2 with its parser and tests, `agents/reviewer.md`,
`full_test_command`, the eval runner with the setups `rules` and `plain`, and `junior-price`, `company-label`,
`discontinued-product` and `outbox-message`. A guard test goes only together with the rule it covers; tests for push, merge, commit and the
record stay, and change only where A and B change the answer.

### Before anything is removed: `main` must offer 2.1.0

We tried it on 2026-12-30: a normal install from `main` gives **3.0.0-rc.4**, not the stable 2.1.0. Everyone who installs or updates
now gets the prerelease, and would get each removal as soon as it is merged with a new version.

**Fix, as the first pull request:** the marketplace entry on `main` points at the tag `v2.1.0` instead of at `main` itself. We tried
that too, in an empty configuration: a new install gives 2.1.0, and a user on rc.4 goes back to 2.1.0 at the next update.
`main` can then change freely. The last pull request points it back. To try 3.0 before that: `claude --plugin-dir <checkout>`.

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

1. `main` offers 2.1.0 (above).
2. A check by hand of what a question from a hook does in each permission mode. The documentation doesn't say it for `bypassPermissions`; a
   comment in our own code says Claude Code can drop the question there when the command also writes in a protected folder. A
   normal session is enough. If questions get lost, A comes back to the owner.
3. The guard's new switch, A and B, and the test result at every commit.
4. The rules at the start of a session, and the reviewer without Bash.
5. Rows 1 to 7, one at a time.
6. The README, written again for what is left: what it does, what it doesn't, the ways around the guard, the rules to copy, the upgrade.
7. `3.0.0-rc.5`: the owner uses it on real work. Then the external review, and 3.0.0 with the marketplace entry pointing at `main` again.

Changes to the guard, and 3.0.0 itself, wait for the external review. The done criteria in `FEATURES.md` apply until row 7, which moves
them to the README.

## Not checked

- What Claude Code does with a setting that names the missing conductor agent.
- How long a session with 3.0 feels with these questions. Only use can show that.
- The size of the new guard. A guess is 700 to 900 lines, because the parser that finds hidden commands stays.
