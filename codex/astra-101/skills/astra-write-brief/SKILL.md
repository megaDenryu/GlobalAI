---
name: astra-write-brief
description: Turn a rough request into a short Astra brief (Goal, Context, Output, Boundaries, Verify, time budget) before a non-trivial task. Use when the ask is vague or the task will run longer than a few minutes. Skip for one-line fixes.
---

# Write the brief

Astra is better at the *how*. Your job is the *what*, for whom, and how you'll know it's done. OpenAI's own line for 6.3: describe the result you need, how to verify it, and which decisions the model can make on its own.

## Procedure

1. Read what the user wrote and the files they point to. Ask at most 2 questions, only if the answer changes the result.
2. Fill the template. Use only the lines that matter.
3. Pick a time budget with the user (see below) and put it in the brief.
4. Show the brief. Start only after the user says go, unless they told you to just run.

## Template

```
GOAL      <what is true when you're done, in one sentence>
CONTEXT   <repro, logs, last good commit, the 1–3 files or sources that matter and why>
OUTPUT    <the artifact: a diff + test, a page, a 20 s clip, a memo, and who reads it>
BOUNDARY  <what must not change; what to check with me before doing>
VERIFY    <the command, measurement or review that proves it; run it before you report>
TIME      <"quick, 5 minutes" | "take 30 minutes, make it polished" | "6 hours, best possible">
If a blocker hits one part, finish the rest and tell me exactly what's left and why.
```

## Time budgets work

Thibault Sottiaux (Codex lead): Astra answers well to time-based constraints, like "Quick, I need this in 2 mins" or "You can take 20 mins on this, no problem it's not urgent and I prefer it to be very polished." Dominik Kundel ran a whole renderer from one prompt that ended with "Work on this for 6h to get the best possible result you can achieve."

## Tell it when you're unsure

"Fix X" gets a literal patch. "Something is wrong here and I don't know why, help me figure it out" gets a diagnosis. Say which one you want.

Sources: learn.chatgpt.com/docs/prompting; developers.openai.com/api/docs/guides/latest-model; x.com/thsottiaux/status/2131634402371518654; x.com/dkundel/status/2131537806073684464.
