# Can a forecast recover a reversal between two people?

Two people can differ in how often they say yes. A harder test asks whether a
forecast can also tell **where their choices reverse**. Consider this invented
example. Each product has the same price for both people. Prices can differ
between products.

| Wave 4 response | Product X at $2.00 | Product Y at $3.25 |
| --- | --- | --- |
| Person A | Yes | No |
| Person B | No | Yes |

A forecast earns full credit here only by recovering all four decisions. Picking
the right product for both people requires the ranking to change across people.

## What a fixed personal offset can explain

Suppose a deterministic forecast says yes when $s(j,p)+a_i \ge t$. Here
$s(j,p)$ can be any shared score for product $j$ at price $p$, $a_i$ is a
fixed personal offset and $t$ is a common threshold.

For X, A's yes and B's no require $a_A > a_B$. For Y the same reasoning
requires $a_B > a_A$. These inequalities cannot both hold. This class of
forecasts can get **at most three of four** cells right on any selected
rectangle. It cannot produce either crossing orientation. The argument also
covers fixed personal thresholds by absorbing them into the offsets.

The bound requires the same personal offset across products and a consistent
tie rule. It does not apply to random draws from an additive probability model,
to product-specific personal scores or to predictors that recompute a personal
offset from a different training subset for each product. A chance forecast
can recover a crossing. One success alone cannot show that a model learned
a stable preference.

## Selection and counting

[The extractor](source.py) matches released responses by anonymous participant
and within-person presentation position. It identifies each product by the
category and description in the Wave 4 rendering. Positions vary by person.
All prices are integer cents.

[The analysis](crossings.py) requires one row per person and product with
complete binary responses and forecasts. For each unordered pair of distinct
products, group people by the exact pair of prices. Within each group keep
people whose Wave 4 choices are 1,0 or 0,1. Pair everyone in the first set
with everyone in the second. Sets of sizes $m$ and $n$ contribute $mn$
rectangles. Each unordered person pair and product pair counts once together.

The code visits one product pair at a time. For each forecast, count the
people on each side who got both choices right. The product of those counts
gives the number of fully correct rectangles. Repeating this calculation for
people who got both choices wrong gives the opposite orientation.

The coverage fields distinguish the full panel (`input_people`, `products`,
`input_rows`) from the selected `rectangles`. The fields `people`,
`person_pairs` and `product_pairs` count distinct participants and pairs
represented in at least one rectangle. An `offer_pairs` count distinguishes
the same product pair at different price combinations. Each such combination
must support at least one rectangle.

## Scoring and interpretation

All rates use the same selected rectangle count as denominator. A person
or product involved in more rectangles has more influence.

| Score | Numerator |
| --- | --- |
| `all_correct` | All four predictions agree with Wave 4 |
| `all_reversed` | Every prediction is the opposite of Wave 4 |
| `predicted_crossings` | Either orientation, the sum of the two counts |
| `net` | Fully correct count minus fully reversed count |

A predictor that reverses frequently but in the wrong direction will have
a high crossing rate and negative net score. A constant predictor and one
that recovers both directions equally often can each have zero net score.
Inspect the separate counts. The selection depends on the observed outcomes,
so these scores describe the matched reversals only. They do not estimate
population purchase accuracy or the prevalence of stable tastes.

`earlier_response` uses each person's earlier answer from the published
pairing. Both source columns render Wave 4 questions. Their agreement cannot
independently establish the price originally displayed in the earlier wave.
All outcomes are survey responses. The released model forecasts use the
source's imputed response files.

## Participant uncertainty

A single person may contribute to many rectangles. For each score, delete
one participant and every rectangle containing that participant. If the
full numerator and denominator are $S$ and $D$, and the deleted participant
contributed $s_i$ and $d_i$, the replicate is
$r_i=(S-s_i)/(D-d_i)$. The signed net numerator follows the same rule.
Use all $N$ participants in the input panel, including those with zero
contribution. With $\bar r$ the mean replicate, the jackknife standard
error is

$$
\mathrm{SE} = \sqrt{\frac{N-1}{N}\sum_{i=1}^N (r_i-\bar r)^2}.
$$

The approximate 95% interval is the original rate plus or minus 1.96 standard
errors. Normal intervals can extend beyond the feasible range. Empty selections
have null rates. If any deletion leaves no rectangles, both the standard
error and interval are null. Identical replicates give no reported interval.

The calculation assumes independent participants and holds the products and
released forecasts fixed. It does not cover sampling different products,
rerunning models, retraining or changing the imputation method. Rare reversals
or a few highly influential participants can make the approximation unstable.
The intervals are descriptive and have no simultaneous coverage guarantee.

## Observed crossings

The [released aggregates](crossings.json) contain **583,774** qualifying rectangles involving 2,055 participants, 317,583 distinct person pairs, all 780 product pairs and 56,720 distinct pairs of offers. Each person can occur many times. We use the Wave 4 outcome and [the same released forecast files](README.md) throughout.

| Forecast | All four correct | All four reversed | Net percentage points (95% interval) |
| --- | ---: | ---: | ---: |
| GPT-4.1 mini, demographics | 6,192 | 5,840 | +0.060 [−0.086, 0.206] |
| GPT-4.1 mini, text | 8,064 | 5,443 | +0.449 [0.283, 0.615] |
| GPT-4.1, JSON | 3,434 | 2,125 | +0.224 [0.129, 0.319] |
| Gemini Flash 2.5, text | 4,305 | 3,586 | +0.123 [0.011, 0.236] |
| Earlier human responses | 158,990 | 1,584 | +26.964 [25.761, 28.166] |

For GPT-4.1 mini with text profiles, 1.38% of these hard examples were recovered and 0.93% were completely reversed. Even the earlier human responses recovered only 27.23%. Four independent fair guesses would recover 6.25% and reverse another 6.25% for zero expected net. Counting hits alone would reward that kind of variability. The net contrast keeps both directions visible.

The exact counts were checked independently by enumerating pairs of people and counting their matching offers in each direction. Run `python -m benchmarks.twins.analysis --cache ../twin-cache --study crossings --verify` after following the [source setup](README.md).
