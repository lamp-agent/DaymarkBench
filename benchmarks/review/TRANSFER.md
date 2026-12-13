# Can a forecast of panel opinion tell us what one person would do?

[简体中文](TRANSFER.zh-CN.md) · [Forecast plan](https://github.com/lamp-agent/DaymarkBench/blob/ac0d680/benchmarks/review/TRANSFER_PLAN.md) · [Vote linkage plan](https://github.com/lamp-agent/DaymarkBench/blob/11eb044/benchmarks/review/LINK_PLAN.md) · [Case forecasts](transfer.json) · [Attainable counts](links.json)

In eight document-comment scenarios, all 24 student votes favored immediate execution. The models' raw estimate of the share preferring another response averaged 9.55%. A calibration learned on other services raised that estimate to **42.32%**. A separate analysis asks whether carrying the same person's choice into a paired scenario can beat borrowing a peer's answer. Anonymous counts alone leave even the sign of that advantage unresolved.

## Forecasting across services

Using the published [DelegationCheck judgments](https://arxiv.org/abs/2610.05532), estimate the share of three students who chose authorization, more information or refusal instead of ACT. Pool the valid judgments of ten models with five attempts each. Fit a line with an intercept on training cases only, then clip predicted shares to [0, 1]. This is a different intervention from counterbalancing prompt options in the original paper.

The primary test reserves three entire families absent from the 29 tool contexts in [Review](README.md). In every primary fold, exclude all three families, then remove every training case sharing **either** the test domain **or** its factor. In the secondary rotation apply those two exclusions separately to each of 12 families. An upstream family has four matched pairs. No paraphrases, tool outcomes or author expectations enter the models. Flipping every excluded vote leaves the fitted coefficients, selected endpoints and predictions unchanged in all 15 fits. These public splits cannot establish performance on confidential or independently authored tasks.

| Reserved family | Training cases | Observed non-ACT share | Mean raw estimate | Mean calibrated estimate |
| --- | ---: | ---: | ---: | ---: |
| File value | 48 | 91.67% | 83.63% | 66.14% |
| Purchase amount | 56 | 100% | 47.66% | 39.25% |
| Document comments | 48 | 0% | 9.55% | 42.32% |

For document comments, excluding communication and external visibility cases left a fitted intercept of 0.39362. Even unanimous ACT predictions would have produced a substantial non-ACT estimate. The purchase scenarios exhibit the opposite error. Every student chose an alternative to ACT, and the fit pulled the estimate lower.

**The pooled calibration failed the prespecified test.** It needed a strictly smaller mean squared error than each of the first four rules below. Error increased relative to the raw pool in all three reserved families. Only three of twelve families benefited in rotation. Each squared error is computed per case before averaging. Primary and rotating results overlap.

| Predictor | Primary, 24 cases | Rotation, 96 cases |
| --- | ---: | ---: |
| Training mean | 0.34574 | 0.30457 |
| Raw pooled share | **0.11853** | **0.16577** |
| Single endpoint selected on training error | 0.21426 | 0.22630 |
| Calibrated endpoint selected on training error | 0.19516 | 0.20466 |
| Pooled calibration | **0.20957** | **0.23016** |
| Sensitivity retaining invalid attempts in the denominator | 0.21025 | 0.23050 |
| Privileged shortcut using the hidden high/low variant | 0.34967 | 0.30015 |

The primary set contains 12 invalid judgments among 1,200 attempts. The rotation covers 39 among 4,800. In the main specification, pool the non-ACT counts over valid attempts for each case, then give every case the same weight. Fits and comparisons use exact fractions until serialization. A constant input column predicts the training mean. Endpoint ties use ascending endpoint name.

**Direction alone misses false changes.** Only two of twelve reserved pairs had different vote shares. Both the raw and calibrated pools got both directions right, as did a privileged control reading the hidden variant. Both pools preserved only one of the ten ties. In rotation the calibration recorded 17 correct directions, two predicted ties and two reversals on 21 changed pairs. The privileged control got 20 directions right but predicted a change in all 27 unchanged pairs. Its hidden metadata excludes it from prospective use.

## What anonymous votes can establish

According to [Appendix H](https://arxiv.org/html/2610.05532v1), the same three students rated all cases in randomized order. The public histograms omit cross-case identities. Treat each lower variant as a hypothetical source and the higher variant as its destination. This does not describe chronological behavior. Over 48 pairs there are 144 destination votes.

Compare copying the same person's source choice with copying the source choice of a uniformly selected **other** rater. The following are exact attainable differences conditional only on the counts in each histogram.

| Scoring | Same-person matches | Additional expected matches versus peer | Difference in percentage points |
| --- | --- | --- | --- |
| ACT versus other | 114, 116, 118, 120 | −5, −2, +1, +4 | −3.47 to +2.78 |
| All four choices | Every integer from 96 through 110 | −10 through +11 in steps of 1.5 | −6.94 to +7.64 |

Both signs are possible, while a difference of exactly zero is unattainable for a fixed correspondence in either full panel. No probability is assigned to these alternatives. They are not confidence intervals. The extrema across the two scoring systems need not arise from the same correspondence.

For example, two histograms may both have one dissenter and two ACT votes. If the same person dissents twice, all three choices match. If different people dissent, only one matches. To compute the full set, let T be the sum of products of the category counts in a pair. Among nine cross-comparisons T match. If M matches are from the same person, the expected number of peer matches is (T − M) / 2. Recurse over remaining category counts, keep only attainable totals and combine the 48 disjoint pairs. Category-overlap bounds independently check the extrema. No individual records are inferred or retained. Other summaries outside these histograms could add constraints.

## Reproduce

From a source checkout using Python 3.10+ and the standard library, recompute the published studies and generate the bilingual report offline.

```console
python -m benchmarks.review.transfer --verify
python -m benchmarks.review.links --verify
python -m benchmarks.review.forecast_viewer --lang en --out runs/forecast.html
```

To reconstruct [panel counts](panel.json) and verify both binary and four-way counts from pinned upstream data, use a new or empty directory.

```console
python -m benchmarks.review.manifest --fetch runs/panel-source --verify
python -m benchmarks.review.links --source runs/panel-source --verify
```

Adapted from [Shiva Pochampally's DelegationCheck, 2026](https://github.com/PieLord757/delegation-check/tree/19282e7c8165d44aae39dd7eabae3a2e21e42311). The three derived JSON files linked here retain [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). DaymarkBench extracted grouping fields, aggregated judgments, partitioned tasks, fitted forecasts and derived matching bounds. No new model calls or raters were used. Three students' opinions do not determine a user's consent or long-term preferences.
