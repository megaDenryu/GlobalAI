---
name: astra-self-audit
description: Audit what was just built, in the same thread that built it, as the engineer who will own it in production - top 10 issues with evidence, fix the top 3, prove each fix. Use at the end of a feature or long run. Skip on trivial changes.
---

# Self-audit

Matt Shumer's 450-billion-token review of Astra lists the weak spots: it can lose sight of goals, simplify problems instead of solving them, and get lazy unless pushed. A self-audit in the thread that has all the context is the cheapest push. It finds product gaps, not just bugs.

## Procedure

1. Stay in the same thread. A fresh chat loses why things were built the way they were.
2. Re-read the original goal and the Verify line. Check each one first.
3. Rank the top 10 issues by impact: bugs, missing states, security, performance, and product gaps the spec never mentioned.
4. Every issue needs evidence: file:line, a failing command, or a screenshot. No evidence, no issue.
5. Try to disprove each of the top 3 once before you fix it. An issue that survives is real.
6. Fix the top 3, prove each fix with the same evidence, and leave the rest as a list.

## Prompt

```
Audit what you just built as if you're the senior engineer who has to own it in
production. First check every item of the original goal and Verify line.
Then rank the top 10 issues by impact: bugs, missing states, security,
performance, and product gaps the spec never mentioned. Evidence for each
(file:line, a failing command, or a screenshot). Fix the top 3 and prove each
fix. Leave the rest as a list for me.
```

Sources: x.com/mattshumer_/status/2131577887836791036; developers.openai.com/api/docs/guides/latest-model (Task completion).
