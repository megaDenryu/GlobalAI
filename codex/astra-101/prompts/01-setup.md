# 01 · Setup

### 1. Audit my instructions against the 6.3 guide
*Once per repo, right after switching. Codex, medium. Adapted from Vox's day-one idea and OpenAI's guide.*
```
Read https://developers.openai.com/api/docs/guides/latest-model (Prompting best practices).
Then review AGENTS.md, every skill under .agents/ and any OpenAI API calls in this repo against it.
Flag, with file and line:
1. Broad rules on formatting, code style or frontend design the guide says to test-remove. Rank them by how much they constrain you.
2. Configs still using Pro mode or Ultrafast.
3. Rules that make you stop for confirmation on tasks that have tests.
4. Tasks with no way to verify the result.
For each: quote my line, quote the guide, propose the smallest diff.
List security and permission rules separately and don't touch them. Show me the plan first. Change nothing yet.
```

### 2. Migrate the project
*OpenAI docs, verbatim. Uses the built-in OpenAI Docs skill.*
```
$openai-docs migrate this project to gpt-6.3-astra
```

### 3. Add the three working-style rules
*OpenAI's own Codex system prompt lines, published in the 6.3 guide.*
```
Add a "Working style" section to AGENTS.md with OpenAI's three Codex system prompt lines from
https://developers.openai.com/api/docs/guides/latest-model: Independent judgment (pushback),
Task completion (change approach within scope), Progress updates (about every 60 seconds).
Quote them exactly. Don't change any other section. Show the diff.
```

### 4. Intent first, before touching a messy project
*Adapted from gabriel1's master prompt.*
```
Before doing anything, read everything I've written about this project, newest first.
Tell me in 3 sentences what I'm actually trying to achieve and who it's for.
List what you'd question. Then propose the simplest version that reaches that goal and how
we'd prove it works. Wait for my OK.
```

### 5. Cost check of my setup
*Ours.*
```
Look at my ~/.codex/config.toml, profiles, AGENTS.md and the last 5 sessions in this repo.
Tell me where I'm overspending: Persistent runs with no check, max effort where medium would do,
subagents on write-heavy work, giant pasted context. One fix per finding, smallest first.
```
