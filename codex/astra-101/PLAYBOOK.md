# The 101% Playbook

The short course behind this repo. It follows my X article [GPT-6.3 Astra: how to get 101% of the best OpenAI model](https://x.com/0xCodez/status/2131667061084446925), updated with what OpenAI's own engineers published in the week after launch. Each chapter ends with the skill or prompt that does it for you.

> The short version of OpenAI's own guide: **write less, verify more, let it run longer.**

---

## 01 · Pick the seat

Astra reaches you through three doors. **Codex** (app, CLI, IDE) is where the viral demos came from. **ChatGPT Work** is for documents, slides and research. The **API** gives you 1.05M tokens of context at $8 in / $40 out per 1M.

One number people miss: Codex runs Astra with a 272,000-token default context, not 1.05M. Big monorepos belong in a well-scoped thread, not in one pasted prompt.

Astra isn't the answer to everything. OpenAI's own docs say to start everyday coding on GPT-6.2 Sol and bring Astra in for a bug that spans several services. Start Astra at **medium**: on OpenAI's launch benchmarks, medium had the top scores and the lowest cost per task.

→ `$astra-pick-seat` · profiles `codex -p astra`, `codex -p astra-deep`, `codex -p sol`

## 02 · Delete before you add

The fastest win is the opposite of what most people do with a new model. OpenAI's 6.3 guide: start with your existing prompt and try removing broad instructions about formatting, coding style and frontend design, one at a time. Those rules patched weaker models. On 6.3 they pin a smarter model to a worse default.

Keep architecture conventions, security boundaries and output formats your app parses. Then add back the three lines OpenAI published from its own Codex system prompt: defend reasoning that still holds, change approach instead of stalling, send a short update about every minute.

→ `$astra-prune-instructions` · [AGENTS.md](AGENTS.md) · prompts 1–3

## 03 · Say what done looks like

Write the **result**, not the steps: Goal, Context, Output, Boundaries, and one line most people skip, **Verify**. Then a time budget. Codex lead Thibault Sottiaux: Astra "answers well to time-based constraints". "Quick, 2 minutes" and "take 20 minutes, make it polished" produce different work on purpose.

Two more moves that change the answer: tell it when you're unsure ("help me figure out why" gets a diagnosis, "fix X" gets a patch), and give it permission to push back.

→ `$astra-write-brief` · prompts 6–12

## 04 · Plan, then goal

If you can't write the Verify line yet, don't start a long run. Use `/plan`, let Astra interview you, then turn the answers into a `/goal` with Outcome, Constraints and Verification. A verification that can't fail is not a verification.

→ `$astra-plan-then-goal` · [goals/](goals/)

## 05 · Run it persistent

Persistent mode gives one request far more time than max effort. Jason Liu (OpenAI) frames it as time-aware control of compute: "an hour between meetings or eight hours overnight". On OpenAI's internal evals it beat max effort by a wide margin (KernelGen 1P: 76.5% vs 60.8%).

It is also the fastest way to burn a week of limits. Use it only when Astra can check its own progress: tests, a metric, a render it can watch. Put the time budget in the prompt. Dominik Kundel's renderer prompt ends with "Work on this for 6h to get the best possible result you can achieve."

→ `$astra-persistent-run` · prompts 13–18

## 06 · Steer, don't restart

Astra folds new input into the running task. Open the preview early. Thomas Ricouard (OpenAI) asks for in-progress screenshots and a URL, and sends feedback "as early as possible to not go too deep in the wrong direction and waste tokens". Good steers are small and concrete: hold the camera and exposure, change one thing, show me the result.

→ `$astra-steer-run` · prompts 19–24

## 07 · Make it watch its own work

6.3 takes audio and video in natively. Use it twice: as **input** (recordings, screen videos, a whiteboard talk-through that becomes a prototype) and as **QA** on its own renders. Every frame can look fine while the motion is wrong. Ask it to check motion between frames, contact points, sync and readability, then to recheck from the same view with the same movement.

→ `$astra-media-input`, `$astra-watch-own-work` · prompts 25–29

## 08 · Build worlds

The most-shared launch posts were places, not benchmarks. OpenAI's Afterlight write-up is the manual: describe the place and the feeling, leave the engine to Astra, start with one room, get a playable link early, then steer from inside. The first walkable room arrived 28 minutes after the first prompt.

For pages and apps, same rule: audience, feeling, one real reference. Delete the 40-line design rules. Screenshot desktop and mobile before you call it done.

→ `$astra-build-world`, `$astra-design-brief` · prompts 30–39

## 09 · Run a team

One Astra is good. Several agents on different approaches, judged against the same criteria, is how testers got the best results. This repo installs five custom agents: `scout` (Luna) maps, `builder` (Sol) ships one work order, `tracer` (Astra high) proves root causes, `eyes` (Terra) checks what's rendered, `judge` (Astra high) scores blind. One writer per file, short summaries back, merge on evidence.

Before you sleep, batch the feedback, set a deadline, allow subagents, give a rule for decisions, and ask for a morning report. That's how OpenAI's launch video was finished overnight.

→ `$astra-team`, `$astra-two-options`, `$astra-blind-judge`, `$astra-self-audit`, `$astra-overnight` · prompts 40–46

---

## Your first evening

1. `bash install.sh`, then `codex -p astra` (5 min)
2. `$astra-prune-instructions` on your main repo; apply the safe cuts (20 min)
3. Rewrite your next real task with `$astra-write-brief` and run it (30 min)
4. Drop one recording or screen video in and try prompt 25 or 26 (10 min)
5. Turn on Persistent mode and start one `/goal` from [goals/](goals/) with a test-based check (5 min)
6. Steer it once from your phone before bed; read the morning report (5 min)

Say what done looks like. Let Astra find the way. Make it watch its own work.
