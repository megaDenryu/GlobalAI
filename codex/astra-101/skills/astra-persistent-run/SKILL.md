---
name: astra-persistent-run
description: Decide whether a task suits GPT-6.3 Astra Persistent mode, start it the right way in the app, CLI or API, and write the brief with a self-check and a time budget. Use for long, hard tasks with a check Astra can run. Skip for everyday work.
---

# Persistent run

Persistent mode gives one request far more time than even max effort: Astra questions its assumptions, uses what it learned from each attempt, and keeps going. Jason Liu (OpenAI) puts it well: it isn't another reasoning level above max, it's a time-aware way to control test-time compute. "I can give Codex an hour between meetings or eight hours overnight."

## 1. Does it fit?

Run it when **all three** are true, otherwise use a normal turn at medium:
- The task has stages (a migration, a world, a renderer, a research report).
- Astra can check progress itself: tests, a metric, a render it can watch, a reference to compare against.
- You can afford it. OpenAI: Persistent mode "can use substantially more tokens on some tasks. You may reach your usage limits sooner."

## 2. Start it

- **ChatGPT desktop app:** Settings > General > Persistent mode, then pick GPT-6.3 Astra and tap **∞** next to the reasoning slider. Effort is fixed while it's on.
- **Codex CLI / IDE (0.178.0+):** `/persistent` toggles it. `/goal` alone, then your task, also starts it on supported models.
- **API:** `background=True`, `tools=[{"type": "clock"}]`, `reasoning={"experimental": {"persistent": {"deadline": "24h"}}}`, no `effort`. Queue time counts toward the deadline; a tool result after the deadline gets HTTP 400; a steer doesn't extend it. See references/api.md.

## 3. The brief

```
<Outcome, one sentence.>
Constraints: <tech, boundaries, no external assets, perf target>.
It counts as done only when <check that can fail>.
Look at your own output as you go (render, screenshot, play it) and fix what looks wrong.
You have <N hours>. Use them to get the best result you can. Split work across subagents where it helps.
Give me a local link / preview as soon as there's something to try.
Send a short update when you finish a stage or change direction.
If time runs out, ship the best working version and a list of gaps.
```

## 4. While it runs

Open the preview early and steer (`$astra-steer-run`). Thomas Ricouard on Afterlight: he asks for in-progress screenshots and a URL, and sends feedback "as early as possible to not go too deep in the wrong direction and waste tokens". When the app shows **Resting**, Codex is waiting between checks and uses no model tokens.

## Don't

- Don't start it on a goal with no finish line ("solve this famous open problem").
- Don't run two Persistent chats on the same files. Use worktrees.
- On a laptop, turn on **Prevent sleep while running**.

Sources: learn.chatgpt.com/docs/long-running-work; developers.openai.com/api/docs/guides/latest-model; x.com/jxnlco/status/2131467472536781021; x.com/Dimillian/status/2132153148768985162; x.com/pvncher/status/2131470647322911217.
