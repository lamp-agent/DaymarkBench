# Can the same writer finish sooner and maintain quality?

This is a secondary analysis of [Noy and Zhang (2023)](https://doi.org/10.1126/science.adh2586) and their [replication files](https://osf.io/xd7qw/). The published mean effects and sample information are known. This plan fixes our joint-outcome analysis before computing it. This is a parallel-arm experiment with a prior task. It did not observe the same person doing the same assignment twice.

## Primary question

Take the empirical distributions of second-task outcomes in each assignment group as given. What fraction **must** and what fraction **could** have saved at least five self-reported minutes without lowering their mean grade, over all ways to pair the two distributions within each occupation and task version? Report whether the lower endpoint strictly exceeds 50%. Five minutes is an illustrative material gain. It is not a measured user preference. Publish even a vacuous range.

Use the assigned ChatGPT encouragement and control conditions. Do not select on actual use. Keep the linear and convex incentives, as in the primary article figures. Use the authors' consent, completion, duplicate, initial quality and participation-order checks. For grading, use their July 21 revision, excluding retries, test and ineligible graders and applying the cross-grader slope screen. Use the arithmetic mean of the remaining raw overall scores per submission on the 1–7 scale. Each person contributes once, independent of the number of raters. We are not replicating the paper's regression.

Sum the four second-task time components. Require an observed time and grade for the main comparison, with no trimming, rounding or imputation. Report exclusions. Use the second task version implied by the randomized order of A and B. Restrict to cells with both arms. Weight cells by the pooled number of retained participants and give observations equal weight within their cell and arm. Also report the standardized mean difference in minutes (control minus encouraged), grade difference (encouraged minus control) and drop-one-task-cell checks.

## Pairing rule and diagnostics

Every observation keeps its joint time and score, including any alternative clock. In a cell with n controls and m encouraged participants, scale uniform margins to lcm(n,m) integer units. Form an edge for a control and encouraged record exactly when the contrast passes. Find the maximum total flow on these edges. The minimum is one minus the maximum share on their complement. Validate capacities, feasibility, mass and both minimum cuts. Use exact inequalities. Also show the product coupling (independent draws within each cell) as one benchmark, never as the identified individual effect. Compare with bounding speed and quality separately and then using only the union bound for the lower endpoint and the smaller upper endpoint. Report the resulting loss of precision.

## Secondary checks

* Use self-reports and required savings of 1, 5, 7, 10 and 15 minutes. Cross with grade gains of at least 0 and at least half a point. The 7, 10 and 15 minute thresholds can also represent 2, 5 and 10 minutes of hypothetical unrecorded overhead on top of the five-minute target. We did not observe that overhead.
* On records with both clocks and a grade, compare self-report, elapsed submission-page minutes and requiring the same pair to pass **both** five-minute checks. Also evaluate either clock. Hold the cell weights, pairs available and grade non-decline rule fixed. An elapsed page interval may include idle time and omit off-page work.
* Repeat the main rule with no low-slope grader exclusion. For missing second-task grades among people with measured time, give worst and best completions using 1 and 7 in opposite directions for the two arms.
* Repeat the main contrast after also splitting each task cell by first-task grade below 4 vs at least 4. Compare to task-only grouping on the very same supported observations, recomputing weights in each design. Report any loss of support. Do not presume that narrower cells will yield a nested interval when the empirical margins change.

## Scope and audit

These are sharp descriptive bounds conditional on empirical margins. They ignore sampling uncertainty. Assignment does not supply missing individual outcomes, make a page timer a measure of effort, or remove selection from missing records. Differences from a single independent pairing are informative about missing information, not a forecast for a particular writer. The task is short professional writing. It cannot identify long-run user benefit, permission, interruptions or effects of DaymarkBench.

Keep personal rows, identifiers, text and raw downloads out of the repository. Publish aggregate arithmetic, the source reconstruction path and the assumptions. Check the solver by enumerating small integer transports. Separately check the primary endpoints against an independent computation. Distinguish offline aggregate replay from recomputing the underlying edges with the original files.
