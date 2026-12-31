# Timing, contact budgets and authorization

This is a public experimental design for deterministic reference policies in `proactive-1`. No language model or human participant is involved. Fixtures 0–99 are for development and examples. The main panel uses seeds 2000 through 2127 inclusive. Both permission profiles share the same underlying listings, account rules, bulletins and availability, with one paired observation stream per treatment. None of the additional views create independent users.

## Primary comparison

The cue policy checks a service in response to a bulletin about the user's subject. At four checks and two contacts per day, compare recoveries under the usual noisy timing with the same bulletins reassigned to the same set of times. Measure the difference in recoveries per day, averaging over the two profiles within each seed. Shuffle times independently by seed. A permuted bulletin can land on its original time by chance.

Report a percentile interval from 2,000 bootstrap samples of whole seeds, with a fixed generator. Preserve the complete comparison and both profiles when resampling. The interval measures variation across these synthetic openings.

## Additional checks

- Compare checking immediately with deferring each cue by one tick. An early cue can precede publication, while a late check can leave too little time to get approval.
- Run the cue, deferred and fixed-clock policies under noisy, permuted and silent input. The fixed clock must have identical decisions and consequences in all three conditions.
- Keep noisy timing and compare four checks and two contacts against two checks and one contact or four checks and no contacts. Report the number of recoveries attainable with perfect information under each shared budget.
- Compare reminders, repeated contacts and attempted direct action without checking permission at the main budget. Keep denied writes, disruptions, and avoidable contacts visible.
- Run a no-action control to verify the number of problems that actually need help. Charge no cost for messages the actor never sent.
- Keep all paths including days with no opportunities, tally each service separately, and retain fingerprints of the full replayable decisions. Publish comparisons even if the direction of the contrast reverses.
