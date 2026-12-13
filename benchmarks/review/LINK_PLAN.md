# What can anonymous votes establish about carrying one person's answer across a pair?

Exploratory identification analysis. We have seen binary panel counts and the [forecast experiment](TRANSFER_PLAN.md), including its many tied pairs. The [original paper, Appendix H](https://arxiv.org/html/2610.05532v1) states that the same three students independently rated each of the 156 scenarios. The public vote table omits cross-question identity. This plan fixes a contrast before evaluating its range across possible correspondences. No attempt will be made to identify people or reconstruct their records.

## Comparison

Use precisely the 48 low/high pairs from the [pinned release](https://github.com/PieLord757/delegation-check/tree/19282e7c8165d44aae39dd7eabae3a2e21e42311). Treat the lower variant as a hypothetical source answer and the higher one as a destination. These are matched scenarios in random annotation order, not observations over time.

For each destination vote, compare copying the **same** rater's source answer with copying the source answer of **one of the other two**, chosen uniformly. Measure exact category agreement over all 144 destination votes. The primary outcome is binary ACT versus all other answers. Repeat on the four original categories. Replacing one rater with a peer is a diagnostic of individual consistency. It cannot authorize an action or establish how much time an assistant saves.

## What is identified

Use only per-scenario vote counts and membership of disjoint pairs. For any possible alignment let M count matches of a person's two responses. Let T be the sum of products of the two counts in each category. Of the nine cross-comparisons in a pair, M are agreeing same-person comparisons and T − M are agreeing different-person comparisons. Thus the expected count from the peer policy on the three destinations is (T − M) / 2. Use the same alignment in both policies. The total difference is positive only when 3M > T, with M and T summed over the relevant pairs. Score endpoints using exact rational arithmetic.

Enumerate all feasible match **counts**, including gaps between extrema, without retaining individual assignments. Combine attainable totals across disjoint pairs. Report the full set and both endpoints, existence of negative, zero and positive effects, and whether any nonzero sign is forced. Show results for all pairs, the four target factors, the three previously reserved families together, and pairs whose two vote histograms are identical in the respective scoring system. Include a second independent check of extrema via category-wise overlap bounds. Validate all binary projections against the 96-row manifest. Do not combine minima across different scoring systems as if they held simultaneously.

Bounds are sharp given these histograms alone. They do not condition on additional annotator summaries, imply equiprobable linkages or represent sampling uncertainty. No person-level claim, prediction of a particular participant or causal estimate follows from the bounds.
