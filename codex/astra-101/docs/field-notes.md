# Field notes: what OpenAI's own people say about GPT-6.3 Astra

Collected from public posts and OpenAI pages between Dec 11 and Dec 20, 2026. Short quotes are word for word; everything else is paraphrased. Each line links to the source so you can check it.

| Who | Role (from their profile) | What they recommend | Source | Used in |
| --- | --- | --- | --- | --- |
| OpenAI docs | "Using GPT-6.3" guide | Start with your existing prompt and remove broad formatting, coding-style and frontend rules one at a time; compare on the same tasks. | [latest-model](https://developers.openai.com/api/docs/guides/latest-model) | `astra-prune-instructions` |
| OpenAI docs | Codex system prompt excerpts | Defend reasoning that still holds; change approach within scope instead of stopping; a short update about every 60 seconds. | [latest-model](https://developers.openai.com/api/docs/guides/latest-model) | `AGENTS.md` |
| OpenAI docs | Long-running work | Persistent mode for multi-stage work; define Outcome, Constraints, Verification; it "can use substantially more tokens". | [long-running-work](https://learn.chatgpt.com/docs/long-running-work) | `astra-persistent-run`, `astra-plan-then-goal` |
| Eric Lim | Applied, OpenAI | Revisit AGENTS.md; focus on outcome, constraints and acceptance criteria; let it challenge assumptions; start at medium effort. | [Dec 11](https://x.com/ericlim/status/2131515954270236760) | `AGENTS.md`, `astra-pick-seat` |
| Thibault Sottiaux (Tibo) | Codex & ChatGPT, OpenAI | Astra "answers well to time-based constraints": "Quick, I need this in 2 mins" vs "You can take 20 mins on this". | [Dec 12](https://x.com/thsottiaux/status/2131634402371518654) | `AGENTS.md`, `astra-write-brief` |
| Thibault Sottiaux | Codex & ChatGPT, OpenAI | The 3x usage on GPT-6.3 Astra is permanent. | [Dec 13](https://x.com/thsottiaux/status/2131981965352116608) | `astra-pick-seat` |
| Jason Liu | OpenAI | Persistent mode is a time-aware way to control test-time compute: an hour between meetings or eight hours overnight. 24h Instructor rewrite: 31,378 → 15,683 lines. | [Dec 11](https://x.com/jxnlco/status/2131467472536781021) | `astra-persistent-run`, prompt 17 |
| Eric Provencher | Codex DX, OpenAI | Read the long-running-work docs before trying Persistent mode; use it for your most ambitious or creative tasks. | [Dec 11](https://x.com/pvncher/status/2131470647322911217) | `astra-persistent-run` |
| Dominik Kundel | DevX, Codex, OpenAI | One Persistent prompt with a 6h budget built a GPU renderer from scratch. Directed the launch video from one thread with batched feedback and a deadline. | [renderer](https://x.com/dkundel/status/2131537806073684464), [article](https://x.com/dkundel/status/2131522632688291959) | `astra-overnight`, prompt 16 |
| Thomas Ricouard | Developer Experience, Codex, OpenAI | Describe the place and feeling, start with one room, ask for a local link early, steer from inside, send screenshots with the movement that shows the bug. | [blog](https://developers.openai.com/blog/building-afterlight-with-astra), [thread](https://x.com/Dimillian/status/2132153148768985162) | `astra-build-world`, `astra-watch-own-work` |
| Thomas Ricouard | Developer Experience, Codex, OpenAI | Had Astra study real walking, running and swimming footage with video understanding before animating. | [Dec 15](https://x.com/Dimillian/status/2132850781275505054) | `astra-media-input` |
| Thariq Shihipar | OpenAI | Recorded himself drawing mockups on a whiteboard and talking through the flow; Astra made it into an interactive mockup. | [Dec 11](https://x.com/trq212/status/2131482656366121032) | `astra-media-input`, prompt 25 |
| Peter Steinberger | OpenClaw creator | Native audio and video make many use cases "significantly better, faster and cheaper". His Codex workers default to GPT-6.3 Astra, high reasoning. | [Dec 14](https://x.com/steipete/status/2132570587646365909), [agent-scripts](https://github.com/steipete/agent-scripts) | `astra-media-input`, `astra-pick-seat` |
| Gabriel Chua | DX Engineer, OpenAI | A one-shot "hello world" film prompt: a role, an emotional target, hard limits, full freedom inside them. | [Dec 11](https://x.com/gabrielchua/status/2131510090822029437) | prompt 39 |
| Romain Huet | Head of Developer Experience, OpenAI | An interactive film you can walk into: Blender render to WebGL mid-flight. | [Dec 19](https://x.com/romainhuet/status/2134115830837526898) | `astra-build-world` |
| OpenAI Codex repo | Orchestrator prompt | If sub-agents are running, wait for them before yielding; never `git reset --hard` or `git checkout --` unless asked. | [orchestrator.md](https://github.com/openai/codex/blob/main/codex-rs/core/templates/agents/orchestrator.md) | `AGENTS.md`, `astra-team` |

## From builders outside OpenAI

| Who | What they found | Source | Used in |
| --- | --- | --- | --- |
| Matt Shumer | 450B tokens in a week: great engineer and 3D, but can lose sight of goals and simplify problems unless pushed. Gauntlet loop prompt. | [review](https://x.com/mattshumer_/status/2131577887836791036), [loop](https://x.com/mattshumer_/status/2132208873868292126) | `astra-self-audit`, `astra-blind-judge` |
| Pavel Rabtsevich | 617 subagents in a week; build two options side by side; describe look and feel, let Astra pick the tools. | [1](https://x.com/p_rabtsevich/status/2131502813192888633), [2](https://x.com/p_rabtsevich/status/2131502816808362351) | `astra-two-options`, `astra-design-brief` |
| Gegam | Tell it you're unsure and ask for help diagnosing, instead of "fix X". | [Dec 7](https://x.com/Gegam245074/status/2129746949481840656) | `astra-write-brief`, prompt 8 |
| Vox | Pulled the three Codex system prompt lines into AGENTS.md. | [Dec 12](https://x.com/Voxyz_ai/status/2131539538401255699) | `AGENTS.md` |
