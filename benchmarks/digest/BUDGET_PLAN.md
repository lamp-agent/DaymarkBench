# Same contacts, different conclusions?

The first [protocol](https://github.com/lamp-agent/DaymarkBench/blob/8539cb2/benchmarks/digest/PLAN.md) gave the same cap to every path. At cap two the optimum is 22 successes and 40 contacts across 24 cases. Forcing a wait gets 19 with 19 contacts. Four cases gained, one lost. Both of the optimal policy's misses were permanent shifts. We have seen the first results. The calculations below are exploratory and use the same simulation.

## Joint budget

Retain the standard condition with equal weights. Fix a maximum of **two contacts on each trajectory** and now also require the sum across all 24 paths to stay within B for every integer B from 0 to 48. This is a design constraint on a single deterministic policy evaluated on the specified panel. The assistant cannot observe B being spent on other cases, pool real users, adapt to the order of testing or convert ties to fractional success. Do not mix policies across identical histories.

Enumerate the exact nondominated outcomes for each opening and for unrestricted choice. At every B maximize safe completions, then minimize total contacts. For an infeasible opening report null. Find the smallest total at which a policy starting with a contact can **strictly** beat all policies that wait one tick. Show the opportunity cost of early contact at B = 24, 32 and 40, even if waiting wins. Repeat with a maximum of three per trajectory (B = 0 through 72). Publish witnesses for each change in the optimum and replay them against the shared-history rule.

## Who bears the errors?

At the same maximum completion and minimum cost at each budget, allow an additional tie break. Maximize the least number of successes in the three intent groups (each has eight paths). The deterministic main analysis previously broke ties only by action order. Keep all allocations with equally good worst-group performance. Show whether the cap-two policy can distribute misses more evenly without giving up an outcome or spending more.

Also find the best attainable worst-group count without a total success target. For each cap, report the lowest contact total needed to reach it, and the best total success at that cost. The grouping is an audit of latent intent, never an observable policy input. The simulation gives no basis to infer demographics or a socially optimal distribution.

Use exact integer addition on observation branches. In intermediate states, a point can be removed only if another policy costs no more and succeeds at least as often in **each** intent group. Retain one executable witness per identical vector. Independently check the scalar frontiers without the three-way tie break. Include case-by-case histories or the canonical action tapes needed to reconstruct the witnesses. Do not optimize the conditions, cap, panel or contact weights after inspection.
