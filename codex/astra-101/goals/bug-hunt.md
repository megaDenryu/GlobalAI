Find and fix <bug>.

Outcome:      <What happens> no longer happens, and a test fails if it ever comes back.
Constraints:  Don't change <public API / schema>. Don't touch <area>.
Verification: Reproduce it first and show me the repro. Prove the root cause (file:line, log, bisect).
              Fix it in the smallest place. The repro now passes 50 runs in a row; full suite green.
Time:         <N> minutes. If you can't reproduce it in <M> minutes, stop and tell me what you tried.
