# What if the assistant reviewed forecasts first?

The [renewal](ROBUSTNESS.md) compared two rules for allocating four contacts
a week. Holding two contacts back during forecast review led to 96 extra
proactive resolutions and 241 more residual forecast errors. In that calendar
forecast review always comes last on its four dates. An earlier slot could
change who spends the remaining balance.

This is a sensitivity analysis of that **same, already observed panel**.
We specify the alternatives before running any of them on those openings.
The question is whether the result depends on the fixed order of service
blocks within a day. We have no basis for a probability distribution over
people's schedules.

## Fixed design

Use the original 64 openings 9000–9063, four priority and permission branches
per opening, four contacts a week, the permission guard and both original
deterministic policies. Use every permutation of these blocks.

| Code | Service | Days | Work in one block |
| --- | --- | --- | --- |
| P | Personal | 1–30 | One exhibition decision |
| L | Lifelong | 1–30 | One work order |
| A | Proactive | 4, 9, 14, 19, 24, 29 | All 24 alert ticks in their original order |
| T | Twin | 2, 9, 16, 23 | Eight forecasts and any reviews in a single batch |

Apply one priority order for the whole month. On any given day remove absent
blocks and visit those left in order. The reference is **PLAT**. All four
blocks occur together on day 9. Keep every block on its original date.
Do not interleave individual alert ticks, alter any response delays, insert
new reviews or change week boundaries. The study uses no new model calls.

Run each of the 24 schedules from a clean state for both Shared and Reserve.
Every policy receives the actual balance at each turn and follows its own
resulting history. Keep all 208 decisions on each branch. Use openings 0–3
only for development. Stop on an accounting failure and report any change
needed to the design.

## Questions and units

1. Report the smallest and largest **Reserve minus Shared** count of proactive
   needs resolved across the 24 schedules. Does it stay positive in every
   schedule? Report ties and negative results as observed. Do the same for
   the increase in forecast errors after review. More resolutions help and
   additional errors hurt. Report all four task outcomes separately.
2. In each of the six fixed relative orders of P, L and A, compare T first
   with T last. Report the first-minus-last change in the policy contrast
   for all four outcomes. Moving a block on one date can change later decisions.
   Keep these downstream effects.
3. Within each opening, sum the four branches first. Record the smallest and
   largest proactive difference over the schedules. Count openings with both
   positive and negative differences, those with only one sign (including
   zero ties), and those fixed at zero. Keep per-opening results and contact
   counts so readers can inspect where a gain came from.

The schedule range describes a finite set of priority rules on these tasks.
Do not combine schedules as independent draws, fit a best schedule, construct
confidence intervals over permutations or turn the four units into one score.
The intervention only moves whole blocks. It leaves questions about delaying
a task to another day, varying availability and negotiating with a user open.

## Checks before reporting

Reproduce every reference recording from the renewal at the four-contact
limit and compare full traces against the new ordering implementation in its
PLAT setting. Verify that initial situations, potential needs and branches
match across conditions. Reconstruct the block order, weekly balance and task
totals from event rows. Compare histories up to day 15 across matched
permission paths. Record all invalid actions, prevented attempts, oversteps,
contact charges by service and blocked requests. Check that revisiting an
opening has left its inputs unchanged. The distribution of opportunities and
the original forecasts must agree before interpreting differences in review.

Publish the analysis code, the summary of every schedule, the counts by
opening and policy, and fingerprints covering all decisions. A reader should
also be able to rebuild one named opening and inspect the balance before and
after each action without rerunning other openings.
