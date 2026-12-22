---
name: astra-two-options
description: When torn between two approaches, build both in separate subagents and worktrees against the same acceptance criteria, then compare them side by side and recommend one. Use for design, architecture or algorithm choices. Skip when one option is clearly right.
---

# Two options, side by side

Pavel Rabtsevich ran 617 subagents in his first week with Astra. His best trick: when torn between two ideas, give each to a different agent and look at both versions side by side. Choosing gets easy once you can see them.

## Procedure

1. Write the acceptance criteria **before** either option exists (load time, phone width, keyboard access, a benchmark, a test suite).
2. Create two worktrees (`git worktree add ../opt-a -b opt-a`, same for b). Never let two agents edit the same files.
3. Spawn two `builder` agents, one per worktree, with the same data and criteria.
4. When both finish, capture the same evidence for each: screenshots at the same viewports, the same benchmark, the same tests.
5. Hand both to the `judge` agent with random labels (X and Y), or score them yourself, one line of evidence per criterion.
6. Recommend one. Don't merge. The user picks.

## Prompt

```
I can't decide between <A> and <B> for <thing>. Spin up two subagents, one per
option, each in its own worktree. Same data, same acceptance criteria:
<criteria>. When both are done, screenshot / benchmark them side by side, score
each criterion with evidence, and recommend one. Don't merge anything.
```

Subagent workflows use more tokens than one agent. Use this for decisions that matter.

Sources: x.com/p_rabtsevich/status/2131502813192888633; learn.chatgpt.com/docs/agent-configuration/subagents; learn.chatgpt.com/docs/long-running-work (worktrees).
