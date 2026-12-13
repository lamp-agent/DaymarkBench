# Who should receive a limited number of offers?

This follow-up uses the same [writing study](PLAN.md). We know the results for relative time savings, sample sizes, first-grade support and mean differences. We have not scored the following absolute targets or invitation rules. This is an additional within-study analysis, not an independent trial.

## Main comparison

A service can encourage some writers to use an assistant on their next assignment. Does prioritizing lower first-task scores outperform assigning the same expected number of invitations at random **within each occupation and second-task version**? The experiment assigned encouragement, not either policy. These are offline estimates under empirical standardization, not observed policy deployments.

Use the July grade screen and require both grades and second-task self-reported time. Split at the previously used first-task grade of 4. Let L denote scores below 4 and H scores at least 4. Retain task cells with both arms in both groups. Publish exclusions, arm counts and the smallest subgroup arm. Never merge cells or change thresholds to recover support.

The target is a second-task mean raw grade of at least **5 out of 7** within **20 reported minutes**, both inclusive. The thresholds illustrate a service level for a roughly 20–30 minute writing task. They were not supplied by users. The target is observable for each included submission. It does not mean an improvement over that writer's unobserved alternative.

For task j, let p be the pooled fraction in L. Estimate attainment in each of the four arms by the observed hit fraction. For each group, use the encouraged rate if invited and the control rate otherwise. Standardize to the pooled participant counts. Compare these assignment probabilities in (L,H) order:

* Prioritize L — (1,0).
* Random allocation — (p,p). Drawing exactly the number in L uniformly without replacement has this same expectation.
* No invitations — (0,0). Invite everyone — (1,1). These references use different budgets.

Weight each task by its retained headcount. The primary contrast is prioritize L minus random allocation. Within a task it must also equal p(1−p) times the difference in encouraged-minus-control attainment between L and H. Call the direction consistent only if the overall difference and every leave-one-task-out difference are strictly positive. Report the result regardless of sign. The no-invitation arm may include actual ChatGPT use.

## Checks

1. Repeat for every combination of deadlines 15, 20, 25 minutes and grades 4 and 5. Hold the first-task split fixed. On the intersection with nonmissing page time, score the 20-minute and grade-5 target by report, elapsed page time and requiring both. Keep each submission intact.
2. At the primary threshold count the fewest individual pass/fail changes needed to erase the strict sign of the pooled contrast. Freeze assignments, subgroups, observed sample, weights and invitation rates. A change toggles one binary outcome in one group and arm. Use the largest available opposing change first and check the sum before and after crossing. Zero original difference requires zero changes. This tests sensitivity to the binary outcomes, not whether a change is plausible.
3. Repeat the primary difference after adding one hypothetical success and one failure to each arm of each task and first-grade group, keeping the original standardization weights. These artificial counts are a sensitivity check only.
4. Keep all arithmetic rational up to presentation. Store only cell counts and derived statistics. Do not present small-subgroup estimates as recommendations about real users. There is no interval estimate for a target population. This study ignores onboarding, future learning, repeated user costs, missing outcomes and the cost of grading a prior document. The two assignments differ, and the experiment did not deliver unsolicited invitations at workplace scale.
