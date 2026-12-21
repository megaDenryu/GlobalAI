---
name: astra-blind-judge
description: Run a bounded improve-and-judge loop - one agent improves the work, a separate agent judges old vs new blind against a reference or criteria, and you keep only what wins. Use to push quality on games, scenes, pages or prompts. Skip when a test suite already defines done.
---

# Blind judge loop

Matt Shumer's "gauntlet loop" prompt went around after launch: orchestrate Astra agents in Persistent mode, give them visual understanding so they can play the game and compare it to real footage, have one agent improve, another blind-judge the two, and repeat until ours is better. It works, and it can eat a plan's limits. This skill keeps the loop and adds the brakes.

## Procedure

1. Write the bar: a reference (real footage, a site, a photo) and 3–6 criteria the judge can check.
2. Set the budget: rounds (start with 5) and time. Say what ships if the budget runs out.
3. Each round:
   - `builder` makes **one** focused improvement on a branch.
   - Capture old and new the same way (same camera path, same viewport, same clip length).
   - `judge` gets both with random labels and the criteria. It never sees which is new.
   - Keep the change only if it wins. Otherwise revert and log why.
4. Log every round to `results.tsv`: round, change, winner, scores, tokens or minutes used.
5. Ship small wins as they land so the user can watch it improve.

## Prompt

```
Your job is to make <thing> beat <reference> on: <criteria>.
Loop: one builder agent makes one improvement; record old and new the same way;
the judge agent scores both blind against the reference; keep the change only if
it wins, otherwise revert. Log each round to results.tsv.
Budget: <N rounds or H hours>. Stop early if 3 rounds in a row don't win.
```

## Don't

- Don't let the judge see the labels, the diff or the builder's notes.
- Don't fan out to every subcomponent until a single loop wins on its own.

Sources: x.com/mattshumer_/status/2132208873868292126; learn.chatgpt.com/docs/agent-configuration/subagents (token cost); Andrej Karpathy, autoresearch program.md (keep if better, revert if not, log every try).
