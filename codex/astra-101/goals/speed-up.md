Make <thing> at least <N>x faster on <benchmark>.

Outcome:      <metric> goes from <baseline> to <target> on <cases>.
Constraints:  Public API unchanged. No new dependencies. Don't edit the benchmark or the tests.
Verification: Run the baseline first. After each change, rerun the benchmark and the full tests.
              Keep a change only if the metric improves and tests pass. Log every try to results.tsv.
Time:         <N> hours. Ship the best commit and the log.
