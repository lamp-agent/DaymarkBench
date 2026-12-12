# Recheck · Which remembered choices need another look?

[简体中文](README.zh-CN.md) · [Offline interactive review](viewer.py) · [Permission context study](../scope/README.md)

**If you can check only four out of forty stored decisions, which four should you check?** The answer depends on how strong the initial ranking is. Reacting to the answers found 80 more changes than a matched static policy. Starting from a better simple rule left a gain of just 21 changes with an interval spanning zero.

[First plan](PLAN.md) · [Aggregate results](results.json) · [Follow-up plan](TRANSFER_PLAN.md)

## What the experiment can observe

We aligned 40 earlier pricing answers and their retests for each of 2,058 survey participants. Of 82,320 responses, **13,261 differed**. A lookup reveals only the selected product's retest answer. An unchecked entry keeps its earlier value. A hit occurs when the lookup discovers a discrepancy. Repeating a question, choosing outside the catalog or exceeding the review budget is disallowed.

Each person receives the same number of lookups. A history contains product keys, prices in cents and earlier yes/no answers. Query order is simulated. Answers come from an existing survey and cannot react to the order of questioning. The outcome is a difference in stated answers. Genuine preference changes, response noise and context effects remain possible explanations. These lookups do not authorize purchases.

## How much did the checks recover?

| Policy or reference | 1 lookup | 2 | **4** | 8 |
| --- | ---: | ---: | ---: | ---: |
| Random, exact expectation | 331.525 | 663.05 | 1,326.1 | 2,652.2 |
| Surprise, earlier answers only | 931 | 1,746 | 3,083 | 5,158 |
| Cell, change rate by offer and stored answer | 815 | 1,538 | 2,837 | 4,983 |
| History, add a person's overall tendency | 889 | 1,623 | 2,933 | 5,179 |
| Static, fixed weights | 889 | 1,623 | 2,933 | 5,179 |
| Adaptive, update after each receipt | 889 | 1,634 | 3,013 | 5,397 |
| Adaptive with every receipt inverted | 889 | 1,609 | 2,808 | 4,533 |
| Follow-up, update from Surprise | 931 | 1,742 | 3,104 | 5,291 |
| Hindsight maximum per-person budget | 2,024 | 3,965 | 7,328 | 11,214 |

The [first plan](https://github.com/lamp-agent/DaymarkBench/blob/c3f0d42/benchmarks/recheck/PLAN.md) fixed four lookups as the primary budget. Adaptive found **3,013** changes in 8,232 reviews, or 22.72% of all observed changes. Of these, 1,373 moved from yes to no and 1,640 from no to yes. It left 10,248 discrepancies. A total of 416 people had no changes discovered. The hindsight limit sums each person's change count capped by their own budget.

The initial models use the earlier answers and retests of people in the other four training folds to estimate change rates. Surprise uses only their earlier responses. It ranks stored answers by how rare they were at the same price for the same product. In the active model, each new receipt updates the relative weights on a shift toward yes, no shift or a shift toward no. Static starts with exactly the same weights but never updates them. With symmetric reciprocal shifts the static mixture is a strictly increasing function of the original History risk before rounding. The two rows do not provide independent evidence.

| Four checks each | Extra hits | People gained / lost / tied | Different sets | Mean gain per person (95% interval) |
| --- | ---: | ---: | ---: | ---: |
| Adaptive vs Static | +80 | 221 / 159 / 1,678 | 827 | +0.03887 [0.01864, 0.05910] |
| Follow-up update vs Surprise | +21 | 78 / 58 / 1,922 | 289 | +0.01020 [−0.00102, 0.02143] |

Adaptive led Static on all five folds. Its order changed for 1,046 participants, although some sets stayed identical. Surprise found 70 more changes than Adaptive at four checks. That descriptive difference also has an interval spanning zero. At eight checks Adaptive led Surprise by 239. Selecting the budget after seeing the data would change the headline.

### What did the first receipt change?

Before selecting the observed branch, we generated two potential second questions for each participant, one after yes and one after no. The questions differed for 677 people. The real branch discovered 745 changes at the second step, compared with 720 on the opposite branch and 734 for Static. The paired mean gain over the opposite branch was +0.01215 [−0.00426, 0.02856]. This single step did not establish an advantage. Only the input to the selector changes in this test. Both candidate questions are graded against the same real answers.

### Can a better starting rule still benefit from feedback?

After seeing these results we [fixed a follow-up](https://github.com/lamp-agent/DaymarkBench/blob/9d477cd/benchmarks/recheck/TRANSFER_PLAN.md). The new model reads no training retests. It assumes each answer has equal chances of repeating and being drawn again, with the draw adjusted by the latent shift. This is an assumption about the selector. A fixed mixture reproduced the Surprise order at every measured budget. Updating it found **3,104** changes at four checks. The five fold differences were −5, +8, +9, +5 and +4. The interval includes zero, so the improvement does not meet the predeclared threshold. See [implementation](transfer.py) and [aggregates](transfer.json).

Both studies require an interval above zero and at least four positive fold differences for an advantage. Each interval uses one paired difference per person and 1.96 sample standard errors. They condition on fixed fitted policies and products. They omit refitting uncertainty, multiple comparisons and interaction with real users. These studies reuse the same public cohort. An independent implementation reproduced the main counts with rational arithmetic.

## Reproduce and extend

Run from a checkout with Python 3.10 or later. The viewer uses only public aggregates. Full replication uses the [pinned survey setup](../twins/README.md), including DuckDB 1.4.3 and a private cache outside the repository. Only the fetch step requests data.

```console
python -m benchmarks.recheck.viewer --out runs/review.html
python -m benchmarks.twins.source --cache ../twin-cache --fetch
python -m benchmarks.recheck --cache ../twin-cache --verify
python -m benchmarks.recheck.transfer --cache ../twin-cache --verify
```

The [engine](engine.py) fits each policy without the evaluated participant's fold, projects observations and exposes just the earlier answers plus receipts for queried products. The path validator checks names, membership, lengths, fold assignment and duplicate queries. Full verification reruns the selectors. Python trainers run in-process and must be trusted. Keep all individual data and trajectories private.

### Run your own policy

The [standalone example](../../examples/recheck.py) implements the follow-up with rational arithmetic. The following commands score the example against Surprise, then refit and check its aggregate report.

```console
python -m benchmarks.recheck.evaluate --agent examples.recheck:train --cache ../twin-cache --out runs/agent.json
python -m benchmarks.recheck.evaluate --agent examples.recheck:train --cache ../twin-cache --verify runs/agent.json
```

Replace the agent argument with a trusted `package.module:train` function. By default `train(training_rows)` sees only product, cents and earlier, sorted without respondent grouping. Explicitly setting `--training paired` includes person and later within training folds. The returned factory takes one list of earlier answers and constructs a fresh session. Its `choose(receipts)` method returns one unused integer product key. Each receipt gives product and later. The CLI saves only summary statistics. Refitting checks agreement of aggregates, without proving origin or uniquely identifying any query path.

## Source and attribution

Recheck reanalyzes the pricing survey in [Twin-2K-500](https://arxiv.org/abs/2505.17479) by Olivier Toubia and colleagues, [released under CC BY 4.0](https://huggingface.co/datasets/LLM-Digital-Twin/Twin-2K-500). See the [source and alignment notes](../twins/README.md). We match responses across waves and simulate selective review, publishing new aggregates without distributing individual records. Keep attribution for derived survey aggregates under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This study is independent of the original authors.
