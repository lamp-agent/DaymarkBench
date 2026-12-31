# Does an old answer still belong to this person?

This is a follow-up on a previously studied public cohort. The [earlier studies](../twins/README.md) already report 83.89% agreement between the two sets of pricing responses. The new question concerns **probability error** after matching the offer and the person's exact number of earlier acceptances. The synthetic Twin suite has separate tasks and denominators.

## Inputs and splits

Use the existing [manifest](../twins/manifest.json) and [alignment](../twins/source.py) for the 40 pricing questions in [Twin-2K-500](https://huggingface.co/datasets/LLM-Digital-Twin/Twin-2K-500/blob/f883165a3026fde855dfd448e0cd16443ab257b6/README.md). Use all 2,058 participants with 40 complete earlier answers and Wave 4 retests. Stop on a different cohort or missing data. Each participant has a total `k` of earlier yes answers, including the answer about the current product. Use only numeric product, cents, earlier and later binary answer and the source's participant rank.

Sort ranks by SHA-256 of the ASCII text `daymark-twin-person-v1:{rank}`, breaking ties by rank. Split into two equal participant folds. Split products into two equal sets with the [earlier orientation study](../twins/orientation_model.py) order, SHA-256 of `daymark-context-v1:{product}`, ties by product rank. Score each person-product pair exactly once. Fit with people in the other fold. When evaluating one product half, **only retests on the other product half** enter the fit. Earlier responses on all products are available for learning offer priors.

## Fixed estimates

1. Offer probability `a = (yes + 1)/(n + 2)` among earlier training responses for the same product and price in cents. An empty cell gives 0.5.
2. Profile probability `p = (yes_group + 8*a)/(n_group + 8)` on that offer within the same earlier acceptance band `min(k // 8, 4)`. This profile is a one-number summary. No demographic fields are used.
3. On the training participants and opposite product half, compute each profile estimate leaving out that participant from both counts. For earlier answer `x` and retest `y`, fit a single retention weight `r = sum((x-p)*(y-p)) / sum((x-p)^2)`, truncated to [0, 1], with zero for a zero denominator. Transfer it to the target half. The individual forecast is `p + r*(x-p)`.
4. Each evaluation response eligible for matching has at least one different person in the **same evaluation fold** with the **same product, cents and exact k**. Use the mean individual forecast from all such peers. Give each eligible response the same weight and report how many responses and people qualify. Also report the expected loss from drawing a single peer uniformly. The mean and the draw have different squared errors.

## Decision rule and follow-ups

The primary contrast is pooled peers' mean Brier loss minus the intended recipient's mean Brier loss on the same eligible responses. Squared errors use a binary yes outcome. Report a 95% descriptive interval using a participant delete-one jackknife. Remove all 40 responses for the omitted person, recompute the peer means, singleton exclusions and matched denominator, and hold fits and splits fixed. Use 1.96 times the jackknife standard error around the full estimate. Count the result as support only with a positive lower endpoint and positive point estimates in both participant folds and both product halves.

Show full-panel accuracy (yes at 0.5), Brier loss and ten equal-width calibration bins including 1 in the last bin for the offer, profile, individual and unadjusted earlier answer. At exactly 0, 1, 4 and 8 checks per person remove the least confident forecasts first by distance to 0.5, ties by the fixed product hash order. Count how many errors were identified and how many remain among unchecked answers. Compare policies at four checks descriptively. This assumes each checked answer can be revealed from the survey, without changing any other decision. It measures neither the effort of review nor authority to act.

Publish only aggregates. Results depend on these participants, offers, response alignment, fitted models and the availability of earlier answers about the same products. The survey does not record actual transactions or agent use.

[Twin-2K-500](https://arxiv.org/abs/2505.17479) by Olivier Toubia, George Z. Gui, Tianyi Peng, Daniel J. Merlau, Ang Li and Haozhe Chen is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The analysis changes the prediction target to the retest and derives new probabilities, matched comparisons and simulated review summaries.
