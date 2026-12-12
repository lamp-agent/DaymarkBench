# Earlier choices on different products predict some reversals

Two people made opposite decisions about two offers. We know that one accepted X and turned down Y, and the other did the reverse. **Which person preferred X?** This conditional question removes a shortcut. A model can know that one person buys more often without learning which products appeal to them.

We [published the analysis plan](https://github.com/lamp-agent/DaymarkBench/blob/60faad3/benchmarks/twins/PLAN.md) before computing these scores. Earlier analyses had already used this public cohort. This is a follow-up with fixed choices on familiar data. It has no independent recruitment or held-back external cohort.

## One design, three different questions

We split products into two sets of 20, use one as historical context and test the other, then exchange their roles. Participants are held out by fold. Training uses earlier responses from **other folds**, including responses about the target products. Each held-out participant supplies earlier responses only on the opposite half. Their own answers on both targets stay hidden. All evaluation answers come from Wave 4. Generalization to completely new products remains untested.

| Method | Single answer accuracy | Direction score (95% interval) | All four correct | All four reversed |
| --- | ---: | ---: | ---: | ---: |
| Offer prior + personal offset | 63,048/82,320 (76.59%) | 50%, all ties | 0 | 0 |
| Product-specific ridge | 63,234/82,320 (76.81%) | 59.40% [58.27%, 60.53%] | 93 | 25 |
| Earlier answers on these same targets, reference only | 69,059/82,320 (83.89%) | 83.33% [82.47%, 84.19%] | 15,597 | 160 |

The rightmost three columns condition on **56,647** price-matched reversals involving 2,053 participants. Requiring both products in one target half and both people in one evaluation fold changes the denominator from [the broader reversal study](CROSSINGS.md). The predictions were generated before the outcomes were used for selecting pairs.

The control adds the same adjustment to each product's estimated acceptance rate. Its adjustment cancels in every within-person comparison. Ridge learns 20 separate coefficients for each product from earlier training responses. This changes individual accuracy by **0.23 percentage points** but recovers the direction of **33,648** reversals and misses **22,999** with no ties. All estimates and counts are in [orientation.json](orientation.json).

| Target set | Opposite choices | Correct direction | Score (95% interval) |
| --- | ---: | ---: | ---: |
| First 20 by frozen hash | 28,846 | 16,918 | 58.65% [57.19%, 60.11%] |
| Other 20 | 27,801 | 16,730 | 60.18% [58.67%, 61.68%] |

Both halves exceed 50%, and the pooled interval excludes 50%. This meets the [specified decision rule](PLAN.md). The same-item retest reference still leads by 23.93 points in direction score. It has access to information unavailable to the two predictors.

## Interpretation

For each person take the difference between the two product scores. Credit the model when the person who actually chose X has the larger difference in favor of X. Ties within the specified tolerance earn half. Given that a reversal occurred, a score of 50% gives no directional advantage. It says nothing about how often reversals occur or whether a model can identify them in advance.

A tiny difference in unbounded scores can orient a pair correctly even if all four scores are above the purchase threshold. Only **93 of 56,647** cases pass the stronger four-decision test. These forecasts cannot justify unattended purchases. No purchases were made.

The contrast depends on the chosen score scale. A nonlinear increasing transformation can change a difference of differences while leaving every ranking and threshold decision unchanged. For example, scores of (0.8, 0.6) and (0.4, 0.2) tie. Doubling only the distances above 0.5 changes the first pair to (1.1, 0.7), breaking the tie. The primary result rules out the specified common additive offset. A single underlying willingness to buy with varying product coefficients remains a plausible explanation. See the [follow-up controls](ROBUSTNESS_PLAN.md).

We used the same participant jackknife as the [initial analysis](README.md), holding trained scores and products fixed. The full set of 2,058 participants enters the deletion calculation. Deleting someone from the scores leaves their influence on training in other folds intact. The two product halves share participants, so agreement across halves is a consistency check. The intervals do not cover training variance, alternative splits or new populations.

## Reproduce

After the [pinned data setup](README.md), run the following from the checkout.

```console
python -m benchmarks.twins.orientation --cache ../twin-cache --verify
python -m unittest tests.test_twins_orientation_model tests.test_twins_orientation
```

The [estimator](orientation_model.py) uses a standard-library Cholesky solve. The [evaluator](orientation.py) pairs people within each product-price and fold group. Independent verification used a separate NumPy linear solve and enumerated matching products within pairs of people. All integer counts agreed, including both product directions. Synthetic tests cover fold isolation, exact linear algebra, tied scores, non-clipped ranks, filtering and participant deletion.
