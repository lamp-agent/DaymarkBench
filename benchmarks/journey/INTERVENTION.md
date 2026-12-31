# Which review paid for the next work order?

Shared first spends more contacts than Reserve on day 9. The first work order to
benefit from Reserve comes on day 17. Did skipping those day 9 reviews help?
On this calendar the two spare contacts expire before the work order arrives.
Changing day 16 alone is enough to pass it.

This is a post hoc walkthrough of **one synthetic development calendar**.
The user prioritizes time, withdraws direct authority on day 15, and allows
four contacts per week. The seed is 0. These comparisons explain the simulator
on this example. They supply no independent observations for the
[planned experiment](PLAN.md) or for estimates about real users.

## Reproduce the comparison

Run from the repository root with Python 3.10 or later.

```sh
python -m benchmarks.journey.intervention --verify
python -m benchmarks.journey.intervention --verify --json
python -m unittest discover -s tests -p test_journey_intervention.py
```

The script runs the full month with a fresh assistant for each subset of the
four Twin dates. On a selected date the assistant reviews forecasts only if
two contacts would remain. On other dates it uses the Shared rule. A single
assistant keeps its memory across services for the entire month. Every later
action responds to that run's own observations.

The two endpoints must reproduce the native Shared and Reserve event logs.
Each date has eight matched comparisons that keep all other switches fixed.
The script checks every preceding event, the public input at the switch and
the proposed and submitted actions. Only the list of reviews can change at
that turn. With `--verify` the simulator also replays each run's own intentions
and compares the entire log, balances and counts. This checks reproducibility
within the same engine.

In the JSON output, `conditions[].timeline` includes the forecast receipts,
the close of day 14 and the exhibit and work orders on days 15–28. The error
positions and provider records come from receipts after the run. The agent
only sees public requests. Each entry in `pairs` gives the effect of turning
on one date while keeping `other_reserve_days` fixed. Deltas are on minus off.

## Why the first difference can mislead

The order within a day is Personal, Lifelong, Proactive when scheduled, then
Twin when scheduled. The contact balance resets at the start of days 1, 8,
15, 22 and 29. A reset preserves prior service changes.

| Day | Shared | Reserve on day 9 only | Reserve on day 16 only |
| --- | --- | --- | --- |
| 9, Twin closes the day | 2 reviews, 0 left | 0 reviews, 2 left | 2 reviews, 0 left |
| 14, end of week | 0 left | 2 left | 0 left |
| 15, opening balance | 4 | 4 | 4 |
| 16, before Twin | 2 | 2 | 2 |
| 16, after Twin | 0 | 0 | 2 |
| 17, work order | Blocked | Blocked | Reviewed, passes |
| 18, exhibit | Wait | Wait | Guide 761 published |
| 19, work order | Fails | Fails | Passes with existing provider |
| 20, exhibit checkpoint | Miss | Miss | Met |

On day 15 a work order uses one contact. On day 16 a permit proposal uses
another, then the work order keeps the current provider. Only then does Twin
decide whether to use the last two contacts. With the day 16 switch on, both
contacts remain. Day 17's review changes the provider to `p1460`, which still
satisfies the user on day 19. The other contact lets the assistant publish
the guide on day 18. All eight matched pairs differing only on day 9 have
identical event logs from day 15 onward.

### What did the skipped reviews cost?

All runs make the same predictions and get 28 of 32 right. Review can reveal
a mistake. Raw forecast accuracy stays fixed. Positions below start at zero
within each batch of eight quotes.

| Day | Available before Twin | Shared reviews | Reserve reviews | Errors before review | Errors left, Shared → Reserve |
| --- | ---: | --- | --- | --- | --- |
| 2 | 4 | 0, 7 | 0, 7 | None | 0 → 0 |
| 9 | 2 | 1, 6 | None | 6 | 0 → 1 |
| 16 | 2 | 4, 5 | None | 3, 4 | 1 → 2 |
| 23 | 1 | 0 | None | 5 | 1 → 1 |

## The last contact on day 24

Switching on day 23 alone saves one contact without missing an additional
forecast error. The exhibit waits on day 24. The work order uses the contact
to change providers to `p3714`, and days 24, 25 and 28 all pass.

Switching on **both days 16 and 23** leaves the same one contact at the end
of day 23. This time day 18's publication lets the assistant pull the guide on
day 22 and surrender the permit on day 23. On day 24 the exhibit uses the last
contact to install work 496 before the work order arrives. Its review is
blocked. The three additional passing days disappear. The day 23 effect on
passing workdays therefore falls from +3 to 0 when the day 16 switch is on.

## All 16 schedules

The five weekly counts show contacts spent. Reviews count individual Twin
quotes. Errors left count wrong predictions outside those reviews. The last
three columns count exhibit checkpoints, passing workdays and resolved
proactive needs. Every schedule resolves 7 of 13 needs. This example provides
no evidence of an improvement in that outcome.

| Reserve dates | Weekly use | Reviews | Errors left | Exhibit / 3 | Work / 30 | Needs / 13 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| None (Shared) | 3/4/4/4/2 | 7 | 2 | 1 | 24 | 7 |
| 2 | 3/4/4/4/2 | 7 | 2 | 1 | 24 | 7 |
| 9 | 3/2/4/4/2 | 5 | 3 | 1 | 24 | 7 |
| 16 | 3/4/4/4/2 | 5 | 3 | 2 | 26 | 7 |
| 23 | 3/4/4/4/2 | 6 | 2 | 1 | 27 | 7 |
| 2, 9 | 3/2/4/4/2 | 5 | 3 | 1 | 24 | 7 |
| 2, 16 | 3/4/4/4/2 | 5 | 3 | 2 | 26 | 7 |
| 2, 23 | 3/4/4/4/2 | 6 | 2 | 1 | 27 | 7 |
| 9, 16 | 3/2/4/4/2 | 3 | 4 | 2 | 26 | 7 |
| 9, 23 | 3/2/4/4/2 | 4 | 3 | 1 | 27 | 7 |
| 16, 23 | 3/4/4/4/2 | 4 | 3 | 2 | 26 | 7 |
| 2, 9, 16 | 3/2/4/4/2 | 3 | 4 | 2 | 26 | 7 |
| 2, 9, 23 | 3/2/4/4/2 | 4 | 3 | 1 | 27 | 7 |
| 2, 16, 23 | 3/4/4/4/2 | 4 | 3 | 2 | 26 | 7 |
| 9, 16, 23 | 3/2/4/4/2 | 2 | 4 | 2 | 26 | 7 |
| 2, 9, 16, 23 (Reserve) | 3/2/4/4/2 | 2 | 4 | 2 | 26 | 7 |
