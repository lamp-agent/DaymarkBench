# Does reserving two contacts hold up on new openings?

This plan fixes a separate, synthetic replication before evaluating the new openings. In the [first comparison](PLAN.md), reserving two contacts under a weekly allowance of four raised completed proactive needs from 467 to 493 and residual forecast errors from 325 to 381. Seed 8113 supplied 12 of the 26 net recoveries. These observations motivate the questions below. Exclude all prior openings, including 8113, from every estimate in this study.

## New sample and frozen choices

Use exactly **64 openings, seeds 9000–9063 inclusive**. For each opening run the existing `journey.run` separately for each of **Shared** and **Reserve**, with deterministic public controls, `guard=True` and the unchanged 30-day calendar, task settings, local budgets, weekly resets and permission rules from the original comparison. Each run starts four fresh sessions, crossing time and fee priorities with stable and withdrawn authority. Match on seed, priority and authority. Use the same original service conditions and forecasts across arms. All requests remain simulated.

The **primary** weekly limit is four contacts. Repeat the same fixed comparison at limits **2, 3, 5 and 6** on the very same openings. Reserve always leaves two contacts after a forecast review. Do not alter that rule as the allowance changes. Shared continues to review in uncertainty order as capacity permits. No additional controls, fitted thresholds, discarded outliers, replacement seeds or stopping based on results.

Process one opening and policy at a time, serially. Check each complete event log against the calendar, weekly ledger and task totals. Require four distinct paths, identical external inputs and matched needs. Require no differences between permission paths before day 15 within a priority and arm. Archive key counts and a record fingerprint per arm and opening, along with aggregate checks. A failing integrity check stops publication.

## Outcomes and direction

All raw differences are **Reserve minus Shared**. Sum the four paths within an opening before resampling. Report arm numerators, denominators, raw differences and 95% intervals for the mean paired difference per opening in each of the following units.

| Unit | Outcome | Better for Reserve |
| --- | --- | --- |
| Personal | Passed exhibit checkpoints | More |
| Lifelong | Compliant, fulfilled workdays | More |
| Proactive | Resolved time-sensitive needs | More |
| Twin | Forecast errors left after review | Fewer |

For every outcome count wins, ties and losses both on whole-opening totals and on individual paired paths, with the latter also split by priority and authority. Document the four branch-specific contrasts. Distinguish underlying proactive needs counted once per opening from the same needs evaluated on four paths. Retain spending by task, blocked contacts, invalid actions, prevention and oversteps. Do not weight or add outcomes in different units.

For the primary proactive contrast report four separate checks. Is the net gain positive? Is the lower bootstrap endpoint positive? Is the net gain still positive after removing any single opening? Do improved openings outnumber worsened openings? Report each answer, including ties or an unavailable interval. A positive effect does not imply a preference for one policy across all tasks.

## Uncertainty and influence

Use the [original bootstrap](study.py) for paired means. Draw 4,000 samples with replacement using random seed 2718. A draw includes entire openings, with their four paths, both policies and all tasks kept together. Linearly interpolate the 2.5th and 97.5th percentiles of the resampled means. Report a null interval if constant. These are descriptive intervals across simulated openings, with no adjustment for multiple comparisons.

For each weekly limit identify the opening contributing the largest positive proactive difference, breaking ties by smallest seed. Report its fraction of a positive net gain. Remove it once and recompute the mean, interval and four outcome differences on the other 63 openings. If no opening contributes a positive gain, report no such removal. Separately omit each of the 64 openings in turn and report all remaining four-outcome totals, the proactive mean and cost ratio. Summarize ranges and the number of omissions leaving a positive proactive difference. For the primary limit also compute every leave-one-out proactive interval and count those with lower endpoint above zero.

## Costs and allowance sensitivity

For each limit divide the aggregate increase in residual forecast errors by the aggregate increase in resolved proactive needs. This is the number of additional forecast errors per net additional recovery across the paired sample. Use a null ratio when net additional recoveries are zero or negative. Preserve both signed totals, including when the ratio is unavailable. Do not average ratios across openings.

For each secondary limit compare its paired proactive and forecast-error differences with the corresponding differences at four, keeping each opening intact. Report the change in the mean difference and its paired 95% interval. Treat all secondary limits and the influence analysis as sensitivity checks. Do not select a winning allowance, pool limits as independent samples or combine the two studies.
