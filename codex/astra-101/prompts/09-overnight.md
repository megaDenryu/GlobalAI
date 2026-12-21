# 09 · Overnight

### 44. Overnight batch
*Shape from Dominik Kundel's launch-video night (OpenAI): batched feedback, a deadline, permission to split.*
```
Here's all my feedback for tonight, in priority order:
1. <required>  2. <required>  3. <nice to have>
You have <N> hours; everything ready for review by <07:00>. You can use subagents to divide and conquer.
Don't wait for me. When something needs my decision, make the safest reversible choice, note it,
and keep going. Morning report: what changed, what you chose for me, what's left.
```

### 45. One number overnight
*Shape from Andrej Karpathy's autoresearch: one metric, one commit per try, keep or revert, log.*
```
Push <metric> on <benchmark> overnight. First run the baseline. Each try is one commit on branch
<name>: keep it if the metric improves, revert if not. Log every try to results.tsv (commit, metric,
kept?, note). Don't edit the evaluator. Simpler wins at equal score. Run the full test suite on the
best commit before the morning report.
```

### 46. Morning report
*Ours.*
```
Morning report, in this order: the 3 things I should look at first (with links or previews),
decisions you made for me and why, what failed and what you tried, what's left, hours and
tokens used.
```
