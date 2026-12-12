# Does the forecast fit this person?

A forecast can get 72% of individual answers right and retain almost all of that accuracy after the people are mixed up. Here we test how often the **same forecast on the same offer** works better for its intended recipient. This is an external study of stated choices. Daymark's synthetic agent tasks and these survey outcomes have separate denominators.

## Decisions and evidence

We analyzed 40 pricing decisions from each of 2,058 participants in [Twin-2K-500](https://arxiv.org/abs/2505.17479). Our outcome is the **Wave 4** binary answer. The [original paper, sections 2–4](https://arxiv.org/html/2505.17479v1#S4) describes a different primary comparison using the earlier held-out responses as targets and Wave 4 as a retest. We reverse that direction to use the earlier answer as a reference for forecasting the later one.

Four prediction columns come from the authors' **released, imputed** simulation files. We did not rerun these services. The standard GPT-4.1 mini simulation is byte-identical to the text persona version and enters only once. The earlier answer is informative but is neither a feasible zero-history policy nor a theoretical ceiling.

| Forecast | Accuracy | Another person's forecast | Difference in percentage points (95% interval) | Both correct on disagreements | Both reversed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Always no | 55.90% | 55.90% | 0.00 | 0.00% | 0.00% |
| GPT-4.1 mini, demographics | 58.84% | 58.14% | +0.70 [0.36, 1.04] | 15.39% | 13.40% |
| GPT-4.1 mini, text | 66.87% | 65.60% | +1.27 [1.02, 1.52] | 14.05% | 10.51% |
| GPT-4.1, JSON | 71.66% | 70.50% | +1.15 [0.87, 1.44] | 12.22% | 8.99% |
| Gemini Flash 2.5, text | 66.94% | 65.90% | +1.04 [0.78, 1.30] | 12.32% | 9.35% |
| Earlier response, same person and product | 83.89% | 64.55% | +19.34 [18.88, 19.80] | 58.39% | 3.99% |

Using the text persona in place of demographics with GPT-4.1 mini changes accuracy by **+8.03 points**. With forecasts reassigned within the offer the difference is still **+7.47 points**. The paired difference between the two gains is **+0.57 points** [0.17, 0.96]. This decomposition describes these files. It cannot isolate a causal effect of the representation or the reason a model chose an answer.

Three follow-up questions put the distinction under pressure.

* [Does a short history help?](MEMORY.md) A small logistic model sees up to 39 earlier choices on **other** products. Within a fixed training fold, the offer-only version scores 73.33% and gets exactly zero benefit from assigning its predictions to the right person. This study gives the estimator additional in-domain evidence.
* [Can it predict a reversal?](CROSSINGS.md) Two people face two identical offers and prefer opposite products. A common product ranking and a fixed personal willingness to buy cannot fit all four choices. A correct forecast of individual differences should recover the direction more often than its reverse.
* [What transfers to different products?](ORIENTATION.md) With both targets held out, the two methods have similar single-answer accuracy. Their ability to tell which person prefers which product differs sharply.

## Matched offers and uncertainty

For the next two checks, see [retrieval budgets and the stronger personal-tendency control](FOLLOWUP.md). The product-specific signal survived a stricter comparison. The adaptive selector did not beat a fixed ranking at four lookups.

The numbered pricing fields identify randomized positions, so matching the same column number across people can silently pair different products. We match the same respondent across source files, parse the category, description and price in cents from each Wave 4 presentation, and verify all 164,640 human answer codes against the rendered options. Both paired columns use Wave 4 wording. This checks the released alignment without independently verifying the wording and prices originally shown in Wave 3.

There are 440 distinct product and price combinations, all represented by at least two people with different choices. No rows were excluded for incomplete answers, forecasts or singleton offers. Of 82,320 answers, 36,302 were yes. No prices are rounded into bins.

1. **Own accuracy** weights each eligible person and offer equally. For the control, replace the assigned forecast by the mean correctness of every *other* person's forecast in the same product and price group. A group of size $n$ with $P$ yes responses, $Q$ yes forecasts and $H$ correct forecasts contributes $(P Q + (n-P)(n-Q) - H)/(n-1)$ expected correct answers. Divide the sum by matched rows. This computes the exact expectation, with no random draws.
2. **Identity lift** is own accuracy minus that reassigned accuracy. The result can reflect response tendencies shared across products. It does not estimate the effect of rerunning a model on altered prompts.
3. **Opposite choices** yield 2,734,536 unordered pairs. For each offer, $P(n-P)$ pairs qualify, $TP$ times $TN$ have both forecasts correct, and $FP$ times $FN$ have both wrong. Equal predictions on a pair fall into neither group. These results weight larger, more divided groups more heavily. Inspect both directions because a system that guesses often can register many hits and many reversals.
4. **Uncertainty** uses a participant jackknife. Omit one person and their entire contribution to all offers and pairs together. Recompute each ratio and each paired difference. With $N$ people, the variance estimate is $(N-1)/N$ times the sum of squared deviations of the replicates from their mean. The descriptive normal intervals use 1.96 standard errors. No correction for multiple comparisons is applied.

The intervals treat participants as independent and hold products, imputation and forecasts fixed. They omit uncertainty from training, selection of questions and repeated generation. The pairs overlap extensively. The unit of evidence is never millions of independent subjects. The data measure stated responses, with no record of actual purchases, delegated authority, helpful interruptions or supervision time.

A related [Jev Digital Twin study](https://arxiv.org/html/2612.03130v1) reports within-offer correlations and uses other pricing answers as evidence. The different targets, inputs, data partitions and metrics preclude comparing headline scores.

## Reproduce the aggregates

For a bilingual interactive review of the main study and the first three follow-ups run `python -m benchmarks.twins.viewer --out runs/twins.html` from a checkout. It reads only published aggregate files. No survey download is needed.

From the repository root, choose a private cache outside the checkout. The initial fetch downloads 14 pinned files totaling about 194 MB. They include survey data outside the analysis. Keep the full files private. This optional replication uses Python 3.12 and DuckDB 1.4.3. The benchmark itself uses the standard library.

```sh
python -m pip install duckdb==1.4.3
python -m benchmarks.twins.source --cache ../twin-cache --fetch
python -m benchmarks.twins.analysis --cache ../twin-cache --verify
python -m benchmarks.twins.analysis --cache ../twin-cache --study memory --verify
python -m benchmarks.twins.analysis --cache ../twin-cache --study crossings --verify
```

Only the command with `--fetch` downloads files. The [manifest](manifest.json) fixes the revision, source paths and SHA-256 hashes. Reproduction validates each input before computing [matched offers](analysis.json), [memory](memory.json) and [reversals](crossings.json). Use `--out runs/your-study.json` in place of `--verify` to write a new aggregate. CI uses invented examples, including brute-force enumeration, and never fetches respondent files.

## Attribution

[**Twin-2K-500**](https://huggingface.co/datasets/LLM-Digital-Twin/Twin-2K-500/tree/f883165a3026fde855dfd448e0cd16443ab257b6) by Olivier Toubia, George Z. Gui, Tianyi Peng, Daniel J. Merlau, Ang Li and Haozhe Chen, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We extracted pricing decisions, reconstructed product and price matches, changed the target wave, computed new aggregate statistics and added statistical baselines. We distribute only aggregates from the survey. The data attribution and license remain separate from the MIT software license. No endorsement by the source authors is implied.
