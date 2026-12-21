---
name: astra-overnight
description: Hand Astra a batch of work before you sleep - prioritized feedback, a hard deadline, permission to split work, safe defaults for decisions - and get a morning report. Use when you'll be away for hours. Skip if the work needs your decisions every few minutes.
---

# Overnight run

Dominik Kundel (OpenAI DevX) directed OpenAI's own GPT-6.3 Astra launch video mostly from one Persistent thread. Before bed he sent five messages in eight minutes, ending with a deadline and permission to split the work. He sent one more steer from his phone 45 minutes later. About 5.5 hours in, both cuts were ready with every change.

## Procedure

1. Write all feedback in one message, in priority order. Mark what's required vs nice to have.
2. Give a hard deadline in clock time and a total budget in hours.
3. Allow subagents if the work splits cleanly (separate files, separate scenes).
4. Give a decision rule for when you're not there.
5. Ask for a morning report in a fixed shape.
6. Prevent sleep on the machine; make sure the run has the permissions it needs **before** you leave, or it will pause on the first approval.

## Prompt

```
Here's all my feedback for tonight, in priority order:
1. <required>
2. <required>
3. <nice to have>
You have <N> hours; everything ready for review by <07:00>.
You can use subagents to divide and conquer. Don't let two agents edit the same file.
Don't wait for me. When something needs my decision, make the safest reversible
choice, write it down, and keep going.
Morning report: what changed (with previews), what you decided for me and why,
what's left, and how many hours you used.
```

## Don't

- Don't leave a run whose only check is your taste without a time budget. With a budget, Astra treats the time as its job; without one, it may stop early or run on.
- Don't approve "anything goes" permissions to avoid pauses. Scope them to the task.

Sources: x.com/dkundel/status/2131522632688291959 (his article "What it's like to direct a launch video with GPT-6.3 Astra"); x.com/dkundel/status/2131537806073684464; learn.chatgpt.com/docs/long-running-work.
