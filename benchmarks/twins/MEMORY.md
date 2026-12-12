# How much does a short purchase history tell us?

[The baseline](memory.py) predicts a participant's Wave 4 yes/no choice for one product at one price. It estimates how often people accept that offer, then adjusts for how readily this participant accepted **other** products earlier. The comparison holds the offer model fixed as the personal history grows.

## Inputs and comparison

`memory.predict(rows)` takes the aligned records from [source.py](source.py). It returns new rows in input order and replaces the entire `predictions` mapping with `earlier_0`, `earlier_4`, `earlier_12` and `earlier_39`. The estimator reads only integer `person`, `product`, `cents` and binary `earlier`. The output carries the Wave 4 label through for scoring. No participant's Wave 4 answer, demographic information, language model prediction or free text enters the estimate.

1. Sort distinct person keys. Assign the person at zero-based rank *r* to fold *r* modulo five. For each held-out fold, estimate **every** offer prior from the earlier answers in the other four folds. This includes priors for offers in a participant's personal history.
2. Exclude the target product entirely from that person's earlier history, regardless of price. Sort the remaining products by the SHA-256 digest of the ASCII string `price-history-v1/{person}/{product}` with integer keys in decimal and product ID as a tie-breaker. Use the first 0, 4, 12 or 39 entries. These prefixes are nested and independent of answers and input row order.
3. At budget zero the prediction uses only the offer prior. At positive budgets, fit one personal adjustment per target and prefix. The code requires at least five people and at least 40 distinct products per person. Repeated products within a person are rejected.

For a substitution control, use `memory.fold_map(rows)` on the same full cohort. Exchange forecasts only among **different people in the same fold with the same product and price**. This holds the training sample fixed. Within such a group, the zero-history forecasts must be identical. Groups with no other eligible person cannot support this comparison. Use the same eligible rows for the original and substituted accuracies.

## Estimator

For each exact offer *j*, count earlier yes and no answers in the training folds. A uniform Beta(1, 1) prior adds one observation to each side. The log odds are

```text
L[j] = log((yes[j] + 1) / (no[j] + 1))
```

An unseen offer thus starts at probability 0.5. For a personal intercept *b*, the modeled probability is `sigmoid(L[j] + b)`. The intercept has a standard normal prior centered at zero. A yes on a widely accepted offer adds less evidence for a high intercept than a yes on an unpopular offer. The unit scale is a fixed convention in log-odds units. Neither smoothing nor regularization is fitted to evaluation outcomes.

For a history *H* with earlier choices *y*, the derivative of the log posterior is

```text
g(b) = -b + sum(y[j] - sigmoid(L[j] + b) for j in H)
```

This derivative decreases strictly, so the unique maximizing intercept is at least `-L[target]` exactly when `g(-L[target]) >= 0`. The implementation evaluates this sign directly with odds ratios and `math.fsum`. It predicts yes on a computed tie. No iterative solver or selected stopping threshold is needed.

## Interpretation

The budget counts answers available **per target**. Across many targets the selected answers overlap. The experiment assumes access to structured earlier choices on demand. It does not test retrieval, acquisition cost, dialogue or long-term storage. A comparison with the person's own earlier answer on the target product uses information deliberately excluded here.

The published files render both response sets against Wave 4 questions. They support the released alignment but cannot verify the exact wording and prices participants originally saw. The model assumes a common shift in willingness across products. It cannot learn category-specific preferences, changing price sensitivity or changes over time. A gain on these survey choices alone gives no estimate of real purchases or real-world assistance.

Run `python -m unittest tests.test_twins_memory` from the checkout. The synthetic tests cover fold isolation, target exclusion, order invariance, missing or altered evaluation labels, price matching and agreement with a separate numerical fit.

## Observed history curve

All 82,320 rows have eligible peers in each of the 2,200 offer-by-fold groups. Of those groups, 2,182 contain disagreement. The exact [aggregate estimates](memory.json) use the [participant jackknife](README.md) with fitted predictions held fixed.

| Other products seen | Own accuracy | Reassigned accuracy | Difference in percentage points (95% interval) | Both correct given disagreement | Both reversed |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 73.33% | 73.33% | 0.00 | 0.00% | 0.00% |
| 4 | 74.92% | 71.35% | +3.57 [3.23, 3.92] | 16.65% | 6.61% |
| 12 | 76.03% | 70.27% | +5.77 [5.32, 6.21] | 23.15% | 6.96% |
| 39 | 76.95% | 69.56% | +7.40 [6.90, 7.90] | 27.58% | 6.78% |

The extra answers change two quantities. Own accuracy increases, and using the wrong person's forecast becomes more costly. At 39 answers the 7.40 point assignment difference is much larger than the improvement over the zero-history policy. In particular, interpreting identity lift as the accuracy gained by collecting a history would overstate the improvement.

The original persona experiment held out pricing questions. These baselines have explicit in-domain examples from other people and, for positive budgets, the participant. Do not turn these conditions into a common-input model ranking. We exclude this estimator from [the reversal study](CROSSINGS.md) because holding out just one target still allows access to the other target's earlier answer.
