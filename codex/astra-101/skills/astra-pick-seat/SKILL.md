---
name: astra-pick-seat
description: Choose the model (Astra, Sol, Terra, Luna), the reasoning effort, normal vs Persistent vs subagents, and the surface (Codex, ChatGPT, API) for a task, and explain what it will cost. Use when starting something big or when a task cost more than expected.
---

# Pick the seat

## Models

| Seat | Model id | Use it for |
| --- | --- | --- |
| Lead | `gpt-6.3-astra` | Demanding work across code, apps and research; a bug that spans services; design, 3D, video. |
| Everyday | `gpt-6.2-sol` | OpenAI's own pick for everyday coding and for agents that plan, use tools and check their work. |
| Eyes | `gpt-6.1-terra` | Fast writing, screenshots and vision, computer use. |
| Chores | `gpt-6-luna` | Fast, narrow, repeatable, high-volume work; read-only scans. |

## Effort

Start Astra at **medium**. OpenAI's launch page: at medium, the setting most people use day to day, 6.3 had the top scores and the lowest cost per task on its key benchmarks. Go **high** for tracing complex logic or reviews. Need much more than that on one problem? Don't reach for max; use Persistent mode, which beat max effort on OpenAI's internal evals (KernelGen 1P 76.5% vs 60.8%).

## Mode

- **Normal turn:** most tasks.
- **Persistent (∞, /persistent, /goal):** long, staged work with a self-check. Uses substantially more tokens.
- **Subagents / Ultra:** parallel, read-heavy work; faster, more tokens. On the Navier–Stokes example in OpenAI's docs, Persistent took about 25 minutes and Ultra about 7.

## Surface

- **Codex** (app, CLI, IDE): code and files. Astra's default Codex context is 272,000 tokens.
- **ChatGPT Work:** documents, slides, research with Drive and Slack.
- **API:** 1.05M context, 128K output, $8 input / $0.40 cached / $40 output per 1M tokens.

On ChatGPT plans, Plus, Pro and Business get 3x the Astra usage they had with 6.2 Astra, and Codex lead Thibault Sottiaux confirmed the 3x is permanent.

## When a task cost too much

Check, in order: Persistent on a task with no check; subagents on write-heavy work; a huge pasted context instead of files; max effort where medium would do; a missing time budget.

Sources: learn.chatgpt.com/docs/agent-configuration/subagents (model choice); learn.chatgpt.com/docs/prompting; openai.com/index/introducing-gpt-6-3-astra; developers.openai.com/api/docs/guides/latest-model; x.com/thsottiaux/status/2131981965352116608.
