# How to review in the lean flow

This adds to your own instructions. Keep their order: the requirements, the idea of the solution, the code.

## 1. The requirements

Before you open the plan or the diff, write down from the ticket and its comments:
- each requirement, in the ticket's own words
- the cases that can go wrong
- the places this probably touches: other callers, similar code, permissions, existing data, other projects

Then compare. At diff review, do the same for each statement in the approved plan.
In your report, give each item one line:
`covered (file:line or test) | not covered | not checked`

`not covered` is a blocker. No item may be missing.

Only after your own list, you may read *Findings* in the plan. Check some of them yourself, and repeat at least one of its
searches: a place that was missed there is missed by everyone.

## 2. The idea of the solution

As in your own instructions.

## 3. The code

For each requirement, would its test fail if the requirement were missing?
If not, the test doesn't cover it. Was an existing test changed or removed? Say why.

You don't run tests: a script does that.

## After fixes

Check only the fixes, and what they could have broken.
