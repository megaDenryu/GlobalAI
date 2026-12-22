Migrate <codebase> from <A> to <B>.

Outcome:      Same behavior, every module on <B>, <strict mode / new API> on.
Constraints:  Don't change public exports. Don't upgrade dependencies unless <B> needs it.
              One package at a time; commit after each.
Verification: <type check / build> passes with zero errors. Full test suite passes.
              Report diff stats per package.
Time:         <N> hours. If time runs out, leave every finished package green and list the rest.
Updates:      when you finish a package or change direction.
