---
description: Implement tasks incrementally — build, test, verify, commit. Add "auto" to run the whole plan in one approved pass.
---

Invoke the incremental-implementation skill alongside test-driven-development.
For engineering calculations (Barlow, Area Replacement, Decision Matrix, Hot Tap), follow ASME B31.8 formulas strictly via b31-engineer.

## Modes

- `/build` — implement the next pending task, then stop (careful, one slice at a time).
- `/build auto` — generate the plan if needed, get a single approval, then implement every task without stopping between them.

The arguments select the mode. Treat `auto` (canonical) or `all` as autonomous mode; anything else (or empty) is the default single-task mode.

## Default: one task

Pick the next pending task from the plan. Then:
1. Read the task's acceptance criteria
2. Load relevant context (existing code, patterns, types)
3. Write a failing test for the expected behavior (RED)
4. Implement the minimum code to pass the test (GREEN)
5. Run the full test suite (`python3 -m pytest tests/`) to check for regressions
6. Run the build to verify compilation
7. Commit with a descriptive message
8. Mark the task complete and stop

## Autonomous: the whole plan (`/build auto`)

1. Require a spec (SPEC.md or docs/SPEC.md).
2. Establish a clean baseline (`git status --porcelain`).
3. Plan if needed (`tasks/plan.md`).
4. Single checkpoint for user approval.
5. Execute every task in dependency order (RED → GREEN → regression → build → commit).
6. Stop and ask the user if tests fail, spec is ambiguous, or changes are destructive.
7. Summarize results at the end.
