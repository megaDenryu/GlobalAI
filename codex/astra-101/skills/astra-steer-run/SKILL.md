---
name: astra-steer-run
description: Steer a running Astra task (Persistent, /goal or a long turn) without restarting it - add a constraint, redirect, batch feedback or ask for status. Use when a run is going and something changed. Skip before a run starts.
---

# Steer a run

Old habit: wait for the agent to finish, then correct it. On 6.3 that costs hours. Astra folds new input into the same run and returns to unfinished work in the same turn.

## Steer or queue

- **Steer** adds the message to the current run: change direction, add a missing detail, share new information.
- **Queue** saves it for the next run.
- Desktop app: Settings > General > Follow-up behavior sets the default. CLI: steer and queue are Enter and Tab; the key for steer changed across releases (0.178.0 notes say Tab steers even while a Persistent turn sleeps), so check the composer hint.
- Want a status recap without disturbing the run? Open a **side chat**.

## Good steers are small and concrete

From Thomas Ricouard's Afterlight run (OpenAI):

```
Keep the camera and exposure fixed. Change the sunlit floor from blue to red
and recompute the bounced light. Show me the shaded wall with the floor out of frame.
```

```
The light blinks in this corridor as I walk in and out.
[screenshot] Save this view and repeat the same movement after the fix.
```

## The general shape

```
Steer, don't restart: keep the original goal and all finished work.
New constraint: <one sentence>.
Re-check only the parts this affects, then continue where you were.
Deadline unchanged: <time>.
```

## Batch feedback before you sleep

Dominik Kundel directed OpenAI's launch video from one Persistent thread: five messages in eight minutes before bed, the last with a deadline and permission to split work ("You can use subagents to divide and conquer. In total for all things you have 6.5h"). One more steer from his phone 45 minutes later. Both cuts were ready on time. See `$astra-overnight`.

## Don't

- Don't restart a run to change one detail. You lose the work and the context.
- Don't send ten tiny steers in a row. Batch them, in priority order.

Sources: learn.chatgpt.com/docs/prompting (Steering and queuing); learn.chatgpt.com/docs/long-running-work; developers.openai.com/blog/building-afterlight-with-astra; x.com/Dimillian/status/2132153148768985162; x.com/dkundel/status/2131522632688291959.
