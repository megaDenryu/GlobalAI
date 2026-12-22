# Sources

Checked between Dec 12 and Dec 20, 2026. Text in quotation marks is word for word. Rules marked **ours** are our own. People's roles are taken from their public profiles on the day we checked.

## OpenAI docs and pages

- Using GPT-6.3 (migration, prompting best practices, Codex system prompt excerpts, code-driven animation): https://developers.openai.com/api/docs/guides/latest-model
- Long-running work (Persistent mode, /persistent and /goal, Resting, Outcome/Constraints/Verification, worktrees, Prevent sleep): https://learn.chatgpt.com/docs/long-running-work
- Prompting (Goal/Context/Output/Boundaries, steering and queuing, "Start with GPT-6.2 Sol for everyday coding"): https://learn.chatgpt.com/docs/prompting
- Build skills (skill folders, `$HOME/.agents/skills`, names-only list since 0.176.0, `agents/openai.yaml`, `allow_implicit_invocation`): https://learn.chatgpt.com/docs/build-skills
- Subagents (custom agent TOML schema: `name`, `description`, `developer_instructions`, `model`, `model_reasoning_effort`; model choice; agents inherit the sandbox): https://learn.chatgpt.com/docs/agent-configuration/subagents
- Advanced configuration (profiles: `--profile NAME` overlays `~/.codex/NAME.config.toml`, Codex 0.134.0+): https://learn.chatgpt.com/docs/config-file/config-advanced
- Persistent reasoning in the API (deadline, clock tool, no effort, steering): https://developers.openai.com/api/docs/guides/persistent-reasoning (read Dec 12)
- Introducing GPT-6.3 Astra (medium effort cost per task, 3x usage, Persistent vs max effort evals, 855 website prompts, pricing): https://openai.com/index/introducing-gpt-6-3-astra/
- Building a photorealistic browser game with GPT-6.3 Astra, Thomas Ricouard, Dec 14: https://developers.openai.com/blog/building-afterlight-with-astra
- Codex release 0.178.0, Dec 15 (new chats default to GPT-6.3 Astra; /goal on its own; /persistent; Tab to steer): https://github.com/openai/codex/releases/tag/rust-v0.178.0
- Codex release 0.179.0, Dec 17: https://github.com/openai/codex/releases/tag/rust-v0.179.0
- Codex orchestrator prompt ("If sub-agents are running, wait for them before yielding"; no `git reset --hard` / `git checkout --` unless asked): https://github.com/openai/codex/blob/main/codex-rs/core/templates/agents/orchestrator.md

## OpenAI people on X

See [docs/field-notes.md](docs/field-notes.md) for the full table with links: Eric Lim, Thibault Sottiaux, Jason Liu, Eric Provencher, Dominik Kundel, Thomas Ricouard, Thariq Shihipar, Gabriel Chua, Romain Huet, Peter Steinberger.

## Others

- Andrej Karpathy, autoresearch `program.md` (one metric, keep or revert, log every try): https://github.com/karpathy/autoresearch/blob/master/program.md
- Matt Shumer, review and gauntlet loop; Pavel Rabtsevich, subagents and look-and-feel prompts; Gegam, "tell it you're unsure"; Vox, the three AGENTS.md lines. Links in [docs/field-notes.md](docs/field-notes.md).

## Ours

- The five custom agents, their names, seats and instructions. They follow the schema and model guidance in the Subagents docs.
- The time-budget line in AGENTS.md is our wording of Thibault Sottiaux's tip.
- The bounded version of the blind-judge loop (round budget, stop after 3 losses, results.tsv).
- The 15-line cap on what an agent returns, and the work order shape.
- The installer design: one marked block in AGENTS.md, separate profile files, backups, a second run changes nothing.

## Where sources disagree

- **Default model.** Codex 0.178.0 starts new chats on Astra for eligible accounts, while OpenAI's prompting docs say to start everyday coding on Sol. We ship both profiles and default to Astra at medium for hard work, Sol for everyday.
- **Effort.** Peter Steinberger runs his Codex workers on Astra at high with Fast. OpenAI's launch page and Eric Lim point to medium as the starting point. We default to medium and ship `astra-deep` for high.
- **Steer key in the CLI.** The Prompting docs say Enter steers and Tab queues; the 0.178.0 release notes say Tab steers the current turn in Persistent mode. Check the composer hint in your version.
