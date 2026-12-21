# 02 · Everyday work

### 6. Outcome + verify (bug)
*Shape from OpenAI's prompting docs; the last line is OpenAI's Task completion guidance.*
```
GOAL      <what should be true when you're done>
CONTEXT   <repro steps, logs, last good commit>
BOUNDARY  <what must not change>
VERIFY    Reproduce first, fix, re-run the repro, run the smallest relevant test suite.
          Report the commands and results.
If a blocker hits one part, finish the rest and explain what's left and why.
```

### 7. Trace a bug across services
*OpenAI docs: "For a bug that spans several services, try GPT-6.3 Astra and ask it to trace the failure, fix it, and verify the result."*
```
<Symptom> happens in <service A> but I think the cause is upstream. Trace the failure across
<services>, show me the root cause with evidence (logs, file:line, a failing request), fix it
in the smallest place, and verify end to end with <command>.
```

### 8. I'm not sure what's wrong
*Adapted from Gegam's guide.*
```
Something is wrong with <area> and I don't know why. <What I see>. <What I expected>.
Help me figure it out before changing anything: list 3 hypotheses, test the cheapest one first,
and tell me what you found.
```

### 9. Time-boxed
*Thibault Sottiaux (Codex), verbatim phrases.*
```
Quick, I need this in 2 mins: <task>.
```
```
You can take 20 mins on this, no problem it's not urgent and I prefer it to be very polished: <task>.
```

### 10. Push back on me
*From OpenAI's Independent judgment guidance.*
```
If my suggestion conflicts with what you see in the code or data, say so and explain why.
If you're unsure, investigate before you answer. If you were wrong, name the exact mistake and fix it.
```

### 11. Review with owners' eyes
*Adapted from the Codex subagents docs.*
```
Review this branch against main. Spawn one subagent for security risks, one for test gaps, and one
for maintainability. Wait for all three, then summarize the findings by category with file references.
```

### 12. Write for someone else
*From OpenAI's Writing for others guidance.*
```
Turn these notes into <a customer email / a status update> for <audience>.
Explain <what's affected> and <when to expect an update>. Keep internal troubleshooting out.
```
