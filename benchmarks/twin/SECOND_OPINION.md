# Which of my predictions should I check?

[中文](#中文解读) · [Plan before scoring](https://github.com/lamp-agent/DaymarkBench/tree/38bc733f17159b9500d695204b3c2692ca391165/benchmarks/twin) · [Aggregate results](second_opinion.json) · [Estimation](second_opinion.py) · [Public recount](recount.py)

An assistant has already answered yes to two offers. A second model gives
them scores of 0.10 and 0.49, with a yes cutoff of 0.50. Which answer
should the user check? The second model is less confident about the offer
at 0.49. It has a much stronger reason to doubt the existing **yes** at 0.10.

Our primary comparison uses the **submitting model's own uncertainty**
as the starting point. Checking the answers least supported by a second
model caught **164 more mistakes in 8,232 checks**. Reversing the two roles
caught 27 fewer. The example above contrasts two ways of using the second
model, a separate comparison reported below.

## What the assistant knows

We used 40 pricing answers per person from [Twin-2K-500](https://arxiv.org/abs/2505.17479),
with 2,058 people and their Wave 4 answers as outcomes. A simulated review
reveals one of those answers perfectly. Each person has two separate sets of
20 targets. On each set the models can consult the person's earlier answers
only on the other 20 products. They can also learn from earlier answers of
people in other training folds. We exchange the product halves to cover all
40 answers. The estimators and splits are the ones used in the
[earlier study](../twins/ORIENTATION.md).

Both models start from a smoothed rate for the offer. **A** adds one personal
offset to all target products. **R** learns separate weights for each target
product from the same context. Its score can disagree with A even when both
use exactly the same history. The scores can fall outside [0, 1]. They are
used for ordering and thresholding.

## Same submitted choices, different reviews

In each set a rule chooses two of twenty answers to check. This leaves
74,088 unchecked answers across the whole survey. Each column has the same
8,232 reviews. A got 63,048 and R got 63,234 correct before review.

| Rule for choosing what to check | Errors caught when A submitted | When R submitted |
| --- | ---: | ---: |
| Uniform at random, expected | 1,927.2 | 1,908.6 |
| Offer prior gives the least support | 3,649 | 3,247 |
| Self · closest to the original model's cutoff | 3,822 | 3,763 |
| Uncertain · closest to the other model's cutoff | 3,776 | 3,597 |
| Support · least support from the other model for the original answer | 3,986 | 3,736 |

For a submitted yes, Support gives priority to low scores. For a submitted
no, high scores. A score far across the cutoff takes precedence over one
just on the wrong side. A simulation that only finds the second model's
uncertain items can miss confident disagreements.

### Primary result

With A fixed, Support changed 3,702 selected positions. It found 1,718 errors
on the new positions and gave up 1,554 on the replaced ones. This raises
the hit rate by 1.99 percentage points and leaves **15,286** errors compared
with **15,450** for Self. The gain is 0.0797 errors per person. In 4,000
resamples of whole people the descriptive 95% interval is [0.0374, 0.1224].
The lower endpoint clears the registered threshold. We used the original
models, prices, people, product sets and folds throughout.

| Extra errors found per person | −4 | −3 | −2 | −1 | 0 | +1 | +2 | +3 | +4 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| People | 1 | 10 | 94 | 419 | 881 | 516 | 123 | 13 | 1 |

Support did better for 653 people, tied for 881 and did worse for 524. The
gains were 17, 61, 45, 28 and 13 across participant folds and 110 and 54 on
the two product halves. Neither set of splits gives independent replications.

### What changes the result?

| Total checks per person | Extra caught with A fixed | Extra caught with R fixed |
| --- | ---: | ---: |
| 2 | +162 | −13 |
| 4 | +164 | −27 |
| 8 | +139 | −41 |

The table compares Support to Self. With A fixed at four checks per person,
Self had 11 menus tied across the boundary. Support had none. Even changing
both selected items on all 11 menus could change the gain by at most 22.

As a control we kept A, prices and offers fixed but replaced R's context
adjustment with another person's from the same evaluation fold. Averaging
over all alternatives gives **3,452.34** errors caught, below 3,649 for the
offer prior alone. The 1,690,032 menu–donor combinations repeatedly reuse
the same people. Reassignment changes both general willingness to accept
and product-specific preferences. A still uses the original person's history.

The earlier answer on a target can help a [same-product forecast](README.md).
This comparison asks a different question. Neither direction makes the
current person's earlier answers on its target half available. The two
directions cannot be combined into one batch with all 40 old answers hidden.

## Reproduce

For a quick check with no survey files, use Python 3.10 or newer.

```console
python -m benchmarks.twin.recount
```

This checks aggregate consistency and recomputes the percentiles of the
empirical bootstrap distribution from the nine published counts. Each
draw adds one whole person's difference to a running total. After 2,058
draws the 2.5% and 97.5% quantiles are **76** and **252**. Rounding each
probability down and adding the accumulated missing mass to each cumulative
sum as an upper bound certifies both endpoints. They differ slightly from
the registered 4,000-draw estimates of 77 and 252. This additional calculation
conditions on the published counts. It cannot check how the scores were fit.

To reconstruct the predictions, use the [pinned private cache instructions](README.md#recompute-the-survey-estimates)
and DuckDB 1.4.3. Keep the source documents private.

```console
python -m benchmarks.twin.second_opinion --cache ../twin-cache --verify
```

This is a follow-up using the same survey cohort studied in the project
before. Review order and review quality are assumed. Participants did not
use this assistant. The study measures disagreement with recorded choices,
without transactions, human effort or permission to act. Source data by
Olivier Toubia, George Z. Gui, Tianyi Peng, Daniel J. Merlau, Ang Li and Haozhe
Chen, [Twin-2K-500](https://huggingface.co/datasets/LLM-Digital-Twin/Twin-2K-500/blob/f883165a3026fde855dfd448e0cd16443ab257b6/README.md),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We changed the
prediction target to the retest and calculated the review statistics.

## 中文解读

假设助理已经把两项报价都判为“愿意购买”。另一个模型对它们分别打出 0.10 和 0.49 分，以 0.50
为界。若按第二个模型自己的犹豫程度，会优先复核 0.49。若想找出第一个模型判错的项目，0.10
那项更值得核查。

我们复用了 Twin-2K-500 的 2,058 人、82,320 个复答。每次拿 20 种商品的早期选择做背景，预测另外
20 种。目标商品的本人旧答案不会出现在这组输入里。两组互换后各复核两项。原模型 A 给所有报价
加上一个个人偏移量，第二个模型 R 则为不同目标商品学习不同权重。

固定 A 提交的所有判断，每人共复核四次。优先复核 A 最犹豫的项目能发现 3,822 项错误，优先复核 R
自己最犹豫的项目能发现 3,776 项，按 R 最不支持的原判断复核能发现 3,986 项。相对第一种规则多
发现 164 项，命中率提高 1.99 个百分点。653 人改善，881 人持平，524 人变差。按人重采样得到
人均增益的 95% 区间为 [0.0374, 0.1224]。

把复核用的历史换成同折其他人的，仍用原报价和 A 的原判断，平均只能找到 3,452.34 项错误。
换人会同时改变总体接受倾向和对不同商品的偏好。对调两套模型的角色，固定 R 的判断再让 A 挑选
复核对象，反而少找到 27 项错误。复核策略的效果取决于哪套模型作答、哪套模型复核。

不下载问卷也能运行 `python -m benchmarks.twin.recount`，用上表九个计数独立核对总量和区间。
模拟复核直接揭示问卷复答。它没有测量使用助理的时间、打扰感或真实消费意愿，也不产生付款授权。
