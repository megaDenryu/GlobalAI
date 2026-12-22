---
name: astra-plan-then-goal
description: When the outcome is still fuzzy, interview the user (/plan), then turn the answers into a /goal with Outcome, Constraints and Verification that Astra can check by itself. Use before any long or Persistent run. Skip when the user already wrote a clear goal.
---

# Plan, then goal

The goal text becomes both the first prompt and the completion criteria. If done can't be measured, a long run can't tell good from good enough and keeps going on your tokens.

## Procedure

1. Run in plan mode (`/plan`). Ask the user one question at a time, at most 5: who it's for, what "done" looks like, what must not change, how we'll check it, how long it may take.
2. Propose the simplest version that reaches the goal and how we'd prove it works. Wait for OK.
3. Write the goal in this shape:

```
/goal <outcome in one sentence>

Outcome:      <the result, not the activity>
Constraints:  <tools, boundaries, compatibility, approaches to avoid>
Verification: <tests, a metric with a number, a screenshot or video check>
Time:         <budget, and what to ship if it runs out>
Updates:      when you finish a stage or change direction. If nothing changed, skip it.
```

4. Check the Verification line: could it fail? If not, rewrite it until it can (a test, a threshold, a diff against a reference).
5. Hand off to `$astra-persistent-run` if the task is long, or run it as a normal turn.

## Example from OpenAI's docs

```
/goal Migrate this codebase from JavaScript to TypeScript.
Outcome:      Same behavior, every file in .ts, strict mode.
Constraints:  No explicit `any`. Don't change public exports.
Verification: tsc --strict passes with zero errors. Full test suite passes.
```

Sources: learn.chatgpt.com/docs/long-running-work ("Define what done means"); Codex 0.178.0 release notes (run /goal on its own, then send the task).
