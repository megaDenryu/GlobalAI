---
name: astra-team
description: Plan and run a split across the five astra-101 custom agents (scout, builder, tracer, eyes, judge) - one work order each, one writer per file, short summaries back. Use when the user asks for parallel work or a review by several agents. Skip on small tasks.
---

# Run the team

Subagents keep noisy work (logs, exploration, test output) off the main thread, so the lead stays focused on requirements, decisions and the final result. They also cost more tokens than one agent. Use them on purpose.

## The five seats (installed to ~/.codex/agents/)

| Agent | Model | Job | Edits? |
| --- | --- | --- | --- |
| `scout` | gpt-6-luna, high | Map code, docs, references | No |
| `builder` | gpt-6.2-sol, medium | Ship one work order | Only its files |
| `tracer` | gpt-6.3-astra, high | Root-cause a hard bug | No (may add a failing test) |
| `eyes` | gpt-6.1-terra, medium | Visual and motion QA | No |
| `judge` | gpt-6.3-astra, high | Score versions blind | No |

The lead is your own thread, on Astra.

## Procedure

1. Decide if it splits. Parallel works best for read-heavy work (exploration, tests, triage, review). Be careful with parallel writes.
2. Write one work order per agent:
```
GOAL      <one outcome>
OWNS      <files this agent may edit, or "read-only">
DONE WHEN <checklist>
PROOF     <one command>
RETURN    at most 15 lines: what changed, proof result, what's left
```
3. One writer per file. Writers on overlapping areas get separate worktrees.
4. Say whether to wait for all agents before continuing (usually yes), and what summary to return.
5. Merge on evidence: proof commands green, `eyes` clean, `judge` picked the winner.

## Prompts

```
Review this branch against main. Have scout map the affected code paths, tracer
check the riskiest change for a root-cause bug, and eyes screenshot every changed
screen. Wait for all three, then summarize by category with file references.
```

```
Fix the checkout total drift. tracer finds the root cause first. Then builder
fixes it in the files tracer names, with a regression test. eyes checks the
cart page at desktop and mobile. Don't merge until all three report green.
```

Subagents inherit your sandbox and approval settings; a custom agent's "do not edit" is an instruction, not a separate sandbox.

Sources: learn.chatgpt.com/docs/agent-configuration/subagents; openai/codex orchestrator prompt (wait for sub-agents before yielding); x.com/p_rabtsevich/status/2131502813192888633.
