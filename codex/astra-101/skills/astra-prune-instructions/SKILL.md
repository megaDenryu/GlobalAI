---
name: astra-prune-instructions
description: Audit AGENTS.md, skills and prompts written for older models and remove the rules that now make GPT-6.3 Astra worse, one at a time, with a diff. Use once per repo after switching to 6.3. Skip on a fresh repo with no instructions.
---

# Prune instructions for Astra 6.3

OpenAI's 6.3 guide opens with one move: start with your existing prompt and try removing broad instructions about formatting, coding style and frontend design, one at a time. Rules that patched weaker models pin a stronger one to a worse default.

## Procedure

1. Collect every instruction source: `AGENTS.md` (repo and `~/.codex/`), `AGENTS.override.md`, `.agents/skills/*/SKILL.md`, and system prompts in API calls (`grep -rn "instructions\|system" --include=*.py --include=*.ts`).
2. Sort each rule into one bucket and show the table before you change anything:
   - **Cut first:** "always end with a summary and next steps", "use bullet points", style lectures, long frontend taste rules.
   - **Cut next:** "stop and ask before every change" on tasks that have tests.
   - **Keep:** architecture conventions, security and permission boundaries, output formats the app parses, design tokens of a shipped product.
   - **Broken on 6.3:** `reasoning.mode: "pro"` (remove), `service_tier: "ultrafast"` (use `"fast"` or omit). In Codex, `$openai-docs migrate this project to gpt-6.3-astra` fixes these.
3. Back up each file (`AGENTS.md.bak-astra-101-<date>`), then remove **one** rule per pass.
4. After each pass, rerun the same 3 real tasks at the same effort. Keep the deletion if quality holds; restore it if it drops.
5. Add the working-style block from this repo's `AGENTS.md` if it isn't there.

## Output

A table: rule, file:line, bucket, kept or cut, and the task you used to check it.

## Don't

- Don't touch security, permission or data-handling rules. List them separately.
- Don't delete in bulk. One rule per pass, or you can't tell which one mattered.

Sources: developers.openai.com/api/docs/guides/latest-model (Prompting best practices); Eric Lim, OpenAI, x.com/ericlim/status/2131515954270236760.
