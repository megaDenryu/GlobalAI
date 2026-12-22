# 03 · Persistent mode and /goal

Turn it on: desktop app Settings > General > Persistent mode, then **∞** in the model picker. CLI/IDE: `/persistent`, or `/goal` and then your task. Only with a check that can fail.

### 13. The OpenAI goal shape
*OpenAI docs, verbatim example.*
```
/goal Migrate this codebase from JavaScript to TypeScript. Preserve existing behavior,
compile in strict mode without explicit `any` types, and make the full test suite pass.
```

### 14. Persistent goal, generic
*Adapted from learn.chatgpt.com long-running-work.*
```
/goal <outcome in one sentence>.
Constraints: <tools, boundaries, things to avoid>.
Verification: <tests, metric, screenshot check> must pass.
Deadline: ready for review by <time>. Use subagents if it helps.
Update me when you finish a stage or change direction. If nothing changed, skip the update.
```

### 15. One artifact, 30-minute budget
*Adapted from the prompts that worked in Jason Liu's (OpenAI) launch-night thread.*
```
Build <one artifact> as <single file / repo / printable parts>.
Hard constraints: <tech>, <no external assets>, <perf target>.
It counts as done only when <a test it must survive>.
Record a 20 s capture of the result, watch it, fix what looks wrong.
You have 30 minutes. If time runs out, ship the best working version + a list of gaps.
```

### 16. The 6-hour renderer
*Dominik Kundel (OpenAI), verbatim. One prompt, Persistent, 6h budget, renderer from scratch.*
```
Can you render a 40 second clip of driving through a sparse forest it was shot from the inside
of a car from the POV of the driver. The sun is low at sunset from the left side. The scene should
be photorealistic and cinematic with proper reflects and light artifacts created by the anamorphic
lens. Make the scenery as awe inspiring as possible. Create your own custom renderer in C++ or Rust
to render on GPUs. Work on this for 6h to get the best possible result you can achieve.
```

### 17. Rewrite for speed, measured
*Adapted from Jason Liu's 24h Instructor rewrite (OpenAI): 31,378 → 15,683 lines.*
```
/goal Make <library> <N>x faster with half the code.
Constraints: public API unchanged; every existing test passes; no new dependencies.
Verification: the benchmark in <bench script> shows >= <N>x on <cases>; line count of <src> <= <target>.
Report the before/after numbers at each stage. You have <hours>.
```

### 18. Watch and wait
*Adapted from OpenAI's "Wait for new input" docs. Resting uses no model tokens.*
```
Keep this task open. Every <interval>, check <the PR / the page comments / the CI run>.
When <something changes>, <do X> and reply in the thread. Stop when <condition>.
```
