# A prospective check of a product-specific preference model

## Why this experiment follows the first analysis

The initial matched-offer analysis, the history curve and the hard four-answer counts on the public Twin-2K-500 panel have already been inspected. We saw that general willingness to say yes is predictive. This file fixes a follow-up specification **before** computing its scores. This is exploratory work on the same cohort. No participant data, product split or challenge is secret.

Our question is whether a forecast learned from earlier responses to *other products* can orient an observed preference reversal between two people. No earlier answers to either target item may enter either person's context.

## Fixed design

1. Use [the same complete pricing panel](manifest.json). Wave 4 determines evaluation outcomes. Keep all 2,058 people, all 40 products and all prices. Preserve the [five participant folds](MEMORY.md). No Wave 4 responses enter fitting or prediction. Prior-wave training data from all products come only from people outside the evaluation fold.
2. Sort the 40 stable product numbers by SHA-256 of the ASCII string `daymark-context-v1:{product}`, with the number as tie-breaker. Use the first 20 as historical context and the last 20 as targets. Repeat in the other direction. Every product is evaluated once. Pairs crossing the split are ineligible.
3. For a product and exact price, estimate $q=(1+Y)/(2+n)$ from earlier answers in the four training folds. Use 0.5 if absent. For each person, use the 20 residuals $x_j=y_j-q_j$ of earlier context answers as features.
4. **Additive control** predicts the target's $q$ plus the mean context residual. **Product-specific model** regresses each target's earlier residual on these 20 features in the training population. Fit ridge without intercept by minimizing mean squared error plus $0.05$ times the sum of squared coefficients. Use $q+x^T b$ as the held-out score. Both forecasts use the same context and priors. Scores are unbounded ranks. Do not clip, tune penalties, select a winning split or use any demographic features.
5. Select unordered pairs of people within the same evaluation fold and unordered pairs of targets within one half. For each product, require identical Wave 4 prices across people. Select only Wave 4 binary answers (1,0) and (0,1). Orient the people so the first person says yes to the first product. No filter uses earlier answers or prediction success.

## Endpoints

**Primary** is the fraction of selected reversals oriented correctly by the product-specific model. Compute the difference in scores between first and second product for the first person, minus the same difference for the second person. Give one point above $10^{-9}$, half a point within $10^{-9}$ of zero and zero below $-10^{-9}$. Use each eligible rectangle once. Equal orientation in both directions yields 50%. The additive control must tie on every example. Report wins, ties and losses explicitly.

Use a delete-one-participant jackknife over the full input cohort, omitting each person's contributions to all selected rectangles and holding fitted forecasts fixed. Report a descriptive 95% normal interval as in [the reversal analysis](CROSSINGS.md). The target is conditional on these products and the selected reversal pattern. Report both directions of the split even if one is unfavorable.

**Secondary** outcomes are individual accuracy at score ≥ 0.5 on all held-out rows, and fully correct and fully reversed hard forecasts on the same eligible rectangles. Also score the earlier answers to the targets as a separate retest reference. Those answers are unavailable to both fitted methods. The primary contrast evaluates relative scores even when the four hard predictions would not all cross their thresholds.

## Decision rule for the next iteration

If the interval includes 50% or either product half scores below 50%, treat the evidence for a transferable product-specific signal as inconclusive. Otherwise report the magnitude and the remaining gap to the retest reference. A positive result on one published panel still needs replication on new products and people. Leave this design intact in either case. Any exploratory alternatives must be labeled separately.
