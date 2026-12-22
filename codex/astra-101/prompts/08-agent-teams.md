# 08 · Agent teams

Uses the five custom agents this repo installs: `scout`, `builder`, `tracer`, `eyes`, `judge`.

### 40. Two options side by side
*Idea from Pavel Rabtsevich (617 subagents in a week).*
```
I can't decide between <A> and <B> for <thing>. Spin up two builder agents, one per option, each
in its own worktree. Same data, same acceptance criteria: <criteria>. When both are done, have eyes
screenshot them side by side and judge score each criterion blind. Recommend one. Don't merge.
```

### 41. Root cause, then fix, then look
*Ours.*
```
Fix <bug>. tracer finds and proves the root cause first. Then builder fixes it only in the files
tracer names, with a regression test. eyes checks <screens> at desktop and mobile.
Wait for all of them. Don't merge until all three report green.
```

### 42. Blind judge loop, bounded
*Adapted from Matt Shumer's gauntlet loop prompt, with a budget added.*
```
Make <thing> beat <reference> on: <criteria>. Loop: builder makes one improvement; record old and
new the same way; judge scores both blind against the reference; keep the change only if it wins,
otherwise revert. Log each round to results.tsv. Budget: <N> rounds. Stop after 3 losses in a row.
```

### 43. Divide a big build
*Ours, following the Codex subagents docs.*
```
Plan a split of <feature> into parallel work orders. Each one: goal, files it owns, done-when,
proof command. No two orders may touch the same file. Show me the plan; spawn only after my OK,
then wait for all agents and merge on evidence.
```
