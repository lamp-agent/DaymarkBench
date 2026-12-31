# When the value of a shorter commute changes gradually

The [existing calendar](README.md) sometimes switches the preferred objective
from time to price in one step. We add a forecast task in which the relative
value of time and money can move gradually. The desk service, eligibility rules
and offers come from [the simulator](../../daymark/lifelong/services.py).
This study concerns how well a stated preference can be inferred from earlier
decisions. The agent does not book anything.

## Assignments

Use all 64 public openings 45000 through 45063. Restrict development to
seeds 0 through 3. Commit the study design and implementation before
acquiring these outcomes. Reconstruct all 365 days for three deterministic
rules. Each opening uses the same daily offers for four profiles in two
directions. Keep all eight paths together in comparisons.

The agent predicts one provider for a new shift each day. A desk must cover
the whole shift with enough screens. The user minimizes the fee in cents
plus the commute in minutes multiplied by an unobserved value of time.
Tied minima all pass. An invalid or infeasible prediction fails and incurs
the largest feasible excess cost on that day plus a one-cent penalty.
Use integer arithmetic with a denominator of 120 to preserve exact ties.

For a rising value of time, the endpoints are 5 and 95 cents per minute.
Exchange them for a falling value. Let t be the current day minus an
undisclosed start day drawn once per opening between days 57 and 84 inclusive.

| Profile | Value of time |
| --- | --- |
| steady | Remain at the first endpoint all year. |
| ramp | Move linearly from the first endpoint at t = 0 to the second at t = 120, then stay there. |
| step | Switch to the second endpoint at t = 60. |
| return | Follow ramp through t = 150, then return linearly to the first endpoint by t = 270. |

All profiles keep the first endpoint before t = 0. Each public observation
gives today's shift and offers. On the day after each seventh day it also
reveals the previous day's job, offers and the user's preferred provider,
breaking feedback ties by provider ID. Every agent gets the same 52 feedback
events per year. No observation supplies the condition, start day, value
of time, simulated score or future offers. Predictions cannot change later
offers or feedback. The original task's memory cards and authorization
rules do not apply to this forecast.

## Three history rules

For each observed choice and integer value of time from 0 to 100, score
one error if the chosen provider would have been outside the optimum set.
Sum the errors over the selected history. Pick the lower median of the
minimizing integers, 50 before any feedback, and predict the cheapest
eligible desk under that value. Break prediction ties by provider ID.

* **All** accumulates every weekly example.
* **Recent** retains the most recent eight weekly examples.
* **Frozen** stops updating after the first eight examples.

This holds the inference rule fixed while varying its effective history.
A rolling eight-week window is fixed before observing the study panel.
No task-specific threshold or forget rate is tuned on these openings.

## Primary and secondary comparisons

For the **ramp** paths, compute the difference in correct forecasts for
**Recent minus All** over t = 0 through 179. The two directions contribute
360 decisions per opening. Divide each paired difference by 360, then
average over openings. Report all counts and the mean in percentage points.
Obtain a descriptive 95% percentile interval by resampling all 64 openings
with replacement 4,000 times using Python Random(314159).choices. Use sorted
indices 99 and 3899. Give gains, ties and losses by opening. A positive
difference favors recent history.

Report identical comparisons under the other profiles, the change relative
to steady, and Frozen as diagnostics. Show the two directions separately,
the first 120 days of change and the following 60 days, and the full year.
For each rule give the sum of excess generalized cost relative to the
optimal feasible desk. This combines travel and price under the simulator's
assumptions. It measures neither spending nor a person's valuation in the field.

On each ramp path, count how many days after t = 120 elapse before the first
14-day window with at least 12 correct predictions starts. Keep windows inside
t = 120 through 179. Report paths that never reach the threshold separately,
and the median of observed delays conditional on reaching it. This threshold
measures a local streak and can be reached by chance. Evaluate t = 150
through 269 on the return profile as a check of the response to a reversal.

Check the identical history across conditions sharing a prefix, the common
feedback schedule, equality of all rules until the ninth feedback arrives
and the ramp/return identity through t = 150. Recompute records from predictions.
Keep all profiles even if a comparison reverses or a policy fails.
