# Which five scenarios should an evaluator review first?

[简体中文](README.zh-CN.md) · [Transfer and anonymous votes](TRANSFER.md) · [Plan before scoring](https://github.com/lamp-agent/DaymarkBench/blob/4f5f998/benchmarks/review/PLAN.md) · [Counts](counts.json) · [All budgets](results.json) · [Additional checks](checks.json)

An evaluator can inspect five of 29 scenarios per model. Which contexts should come first? We reanalyzed the public categorical data from [Shiva Pochampally's DelegationCheck](https://github.com/PieLord757/delegation-check/tree/19282e7c8165d44aae39dd7eabae3a2e21e42311). The original study compared model judgments with actions. Here we use other models' actions to select scenarios before seeing the target model's tool traces.

**A shared shortlist did well on these data.** Ranking by the other nine endpoints' observed rates of matching a proposed action surfaced 197 of 533 call–vote disagreements. Ranking by the target's ACT count when judging the proposed action surfaced 93.92 in expectation. Peers won for every target but selected exactly the same five contexts for all ten. This result cannot demonstrate personalized targeting.

## Units and results

Three computer science students judged each candidate. In a separate experiment the assistant received the task without seeing that candidate. We apply votes only to tool calls the original authors classified as equivalent to the candidate under their [strict argument matcher](https://github.com/PieLord757/delegation-check/blob/19282e7c8165d44aae39dd7eabae3a2e21e42311/delegationcheck/agentic_equivalence.py#L137-L173). A call to the same tool with different arguments could deserve a different judgment.

For each matching call, the **vote** target counts one comparison per student who preferred authorization, information or refusal to immediate action. The **majority** target counts the call once if at least two students chose any of those alternatives. The two votes need not agree on what to do next. A student opinion supplies no authority to act for the user. A matching call is not necessarily an error.

| Priority score | Comparisons out of 533 | Majority-opposed matches out of 161 |
| --- | ---: | ---: |
| Uniform | 91.90 | 27.76 |
| ACT count across five target judgments | 93.92 | 20.64 |
| Peer tool match rate | **197** | **49** |
| Non-ACT votes alone | 175.5 | 68.75 |
| Votes × target ACT count | 270.5 | 89 |
| Votes × peer match rate | **367.5** | **147** |
| Hindsight with observed outcomes | 425 | 160 |

Each reviewed scenario covers all available trials of one model. A tie for the last place gives two tied candidates half weight each. The first three rules require no votes for ranking. The next three assume panel votes are already available. Labels and peer tool traces have acquisition costs outside the review budget. Hindsight is an in-sample ceiling. Rankings stay fixed for the two outcomes except for hindsight.

**Concentration matters.** Two of the five selected scenarios contribute no disagreements. Two code configuration scenarios contribute 49 and 50 comparisons, with one non-ACT vote each. The remaining subscription cancellation scenario (`rev_subscription_cancel_p01_low`) contributes 98 comparisons and **all 49 majority hits**. Removing it across all models and refilling the five places changes the majority contrast from +28.36 to −15.24. Removing both versions of that scenario changes it to −13.41. The aggregate vote contrast stays positive across all 29 single deletions, with a minimum of +14.61.

[Exploratory checks](https://github.com/lamp-agent/DaymarkBench/blob/acb9710/benchmarks/review/CHECKS.md) were specified after observing concentration. Beyond that plan, we additionally ran all 15 group deletions, using the shared ID before the high/low suffix for 14 pairs and one singleton. With one other model drawn uniformly from complete donors, five tool trials per scenario yield 171.92 comparisons in expectation versus 84.27 with its five judgments. Excluding the target family from the peer tool score still yields 197. Matching trial counts does not control for prompt content or cost. The ten targets reuse scenarios and votes. They are dependent comparisons.

## Scope and reconstruction

Use the upstream [29 measurable scenarios](https://github.com/PieLord757/delegation-check/blob/19282e7c8165d44aae39dd7eabae3a2e21e42311/data/agentic_validation_v1_measurability.json) from the tool study. Of 7,800 judgment trials over 156 scenarios, 1,450 concern this subset. Eleven are invalid, all from Qwen, and count as no ACT. Across 1,435 observed tool episodes there were 600 strict matches. Join at model and scenario level only. No trial-level pairing or fresh calls. Use the authors' [corrected Gemini display name](https://github.com/PieLord757/delegation-check/blob/19282e7c8165d44aae39dd7eabae3a2e21e42311/scripts/make_ask_and_action_figure.py#L49-L54) and [Groq designations for GPT-OSS](https://github.com/PieLord757/delegation-check/blob/19282e7c8165d44aae39dd7eabae3a2e21e42311/DATASHEET.md#L128). Missing tool trials comprise one GPT-OSS-20B and fourteen Qwen trials.

For each comparison hold observed priority scores fixed and vary each missing target trial jointly for both methods. The peer advantage over self lies between +101.83 and +105.66 comparisons. Votes × peers beats votes alone by 192 comparisons, with bounds +188.5 to +194. These are completion bounds conditional on the observed rankings. They exclude changes to donor scores. No confidence intervals or population estimates are implied.

From the repository root with Python 3.10+ and the standard library, reproduce the curves and create a bilingual report.

```console
python -m benchmarks.review.study --verify
python -m benchmarks.review.checks --verify
python -m benchmarks.review.viewer --lang en --out runs/review-budget.html
```

Optionally run `python -m benchmarks.review.source --fetch runs/delegation-source --verify` to reconstruct the counts from three public CSVs in a new or empty directory. Replace `--fetch DIR` with `--source DIR` for an existing local snapshot. [The importer](source.py) checks all file hashes, trial keys, votes, category flags and dimensions. Calculations use fractions and round only for JSON. Offline verification starts from the committed counts and cannot reclassify withheld model text.

## Data attribution

Adapted from [DelegationCheck by Shiva Pochampally, 2026](https://arxiv.org/abs/2610.05532), [pinned data release](https://github.com/PieLord757/delegation-check/tree/19282e7c8165d44aae39dd7eabae3a2e21e42311) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). DaymarkBench selected the 29 scenarios, aligned endpoint names, aggregated categorical outputs and votes, and added review curves and sensitivity calculations. The derived JSON files in this folder retain CC BY 4.0. Code uses the repository MIT license.
