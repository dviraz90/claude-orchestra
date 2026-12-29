# Briefs and reports

## Brief (conductor → specialist)

Give each specialist only what it needs. A brief has these parts, in order:

```
Role: <role> (<owner label for builders, e.g. builder-2>)
Ticket: <id> — plan: .claude/plans/feature_<id>.md
Task: <task IDs and one line each>
Files you may write: <exact paths / globs, or "nothing">
Inputs: <file:line references, the confirmed red list, findings to fix …>
Hand over to: <teammate name, or "the conductor">
Done when: <observable result>
Check: <command → expected result; one line for each task, see *Before an agent starts* in SKILL.md>
```

Rules for the conductor:

- Name the project's `CLAUDE.md` rules that apply to this task; do not paste
  the whole conversation.
- For a builder, list only the tasks it owns in `.claude/orchestra-owners`.
- For a tester, name the exact test command(s) and the expected outcome
  (red with reason X, or green).
- In team mode, tell each specialist who it hands over to directly.

## Report (specialist → conductor)

```
Result: done | blocked | needs decision
What I did: <bullets, file:line>
Findings / evidence: <bullets>
Open items: <bullets or "none">
Deciding check: <one command> → <expected result>
```

The deciding check is a single command the conductor can re-run to confirm the
result (a test node id, a grep, a `git diff --stat`, a SELECT). The guard hook
sends a report back to its author if this last line is missing.
