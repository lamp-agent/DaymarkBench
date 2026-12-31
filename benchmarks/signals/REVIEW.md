# Which quote should an assistant ask about?

[中文](#中文解读) · [Plan before sampling](https://github.com/lamp-agent/DaymarkBench/tree/1f53752b093ae79004adf07e8b892ef8c913fd51/benchmarks/signals) · [Calendars and decisions](review.json) · [Tie analysis](ties.json)

**Keeping all 8,192 predictions fixed, the assistant found 45 more mistakes
in the same 976 reviews.** It used the initial instructions on work orders
only to choose which quote to ask about.

Suppose a service can deliver earlier for a fee. The assistant estimates
whether the person would pay the fee. It can ask about just one of eight
offers at a time. It keeps at least two weekly contacts in reserve whenever
it asks about a quote.
The [earlier study](README.md) changed both the estimated probabilities and
the choice of offer. We separated those decisions here.

## What changed

A table fitted on 256 other openings estimates the chance of a yes. Pooled
(P) uses the day, category and price band. Initial (I) adds the number of
services whose first work instruction favored time over money. Both use
only information available by the decision. Neither sees past purchases.

We used two starting priorities and continuing grants in each of **128 new
openings**. Each month has four quote dates. A forecast of at least 0.5
counts as yes. When more than two weekly contacts remain, the assistant asks
about the quote closest to 0.5 according to its review rule. Scores use
millionths, with ties settled in display order. Of 1,024 opportunities,
976 receive a review. The other 48 fall on day 9 with at most two weekly
contacts left. A simulated review reveals the correct answer. No one
makes a purchase.

| Forecast | Choose a review | Correct before / 8,192 | Brier ↓ | Errors found / 976 | Errors left ↓ |
| --- | --- | ---: | ---: | ---: | ---: |
| P | P | 6,191 | 0.16800 | 393 | 1,608 |
| P | I | 6,191 | 0.16800 | 438 | 1,563 |
| I | P | 6,261 | 0.16070 | 353 | 1,578 |
| I | I | 6,261 | 0.16070 | 410 | 1,521 |

Each row scores the same quotes. The 2,476 contacts include 976 reviews,
1,188 proactive contacts and 312 contacts during the exhibit task. In every
row the assistant passed 768 of 768 work checkpoints and 7,420 of 7,680
workdays, and resolved 2,124 of 3,030 time-sensitive needs.

## How the 45 arise

For the [primary comparison](REVIEW_PLAN.md) keep the P forecasts. The
selectors agreed 757 times and picked different offers **219 times**.

| On the 219 changes | Initial chose an error | Initial chose a correct forecast |
| --- | ---: | ---: |
| Pooled chose an error | 29 | 36 |
| Pooled chose a correct forecast | 81 | 73 |

The gain is 81 − 36 = 45, or 0.352 fewer unchecked errors per opening of
64 quotes. The descriptive 95% interval from 4,000 paired resamples is
[0.188, 0.523]. Each draw keeps both starting priorities, all dates and the
paired prices together. Initial did better on 51 openings, tied on 58 and
did worse on 19. Leaving out each opening in turn gives means from 0.323 to
0.370. The lower interval endpoint clears the planned threshold of zero.

With I forecasts the same change in review rule finds 57 more errors.
Switching both choices leaves 87 fewer errors. Averaging over the other
choice gives 0.398 fewer errors per opening for review selection and 0.281
for the forecasts. Their interaction is 0.094. These are descriptive.

In the earlier 64 openings I got 11 fewer binary choices right. Here it
gets 70 more right. The Brier score improved on both panels. The choice of
which item to review can matter even if the predictions themselves stay fixed.

## Does the first tied offer explain the result?

This additional check came **after** the main analysis. The registered rule
picks the first closest offer. For P, 526 of the 976 reviews have multiple
equally close candidates. For I there are 513. We hold each recorded
probability and answer fixed and vary the tie priority, using the same
priority for both selectors on a given menu. This is a sensitivity check
on the observed counts. It does not test a separate hypothesis for each order.

| Forecast held fixed | Original | Reversed | Range over 8! shared orders | Uniform mean | Range if order may vary by menu |
| --- | ---: | ---: | ---: | ---: | ---: |
| P | 45 | 55 | 38–62 | 50.5 | 14–85 |
| I | 57 | 61 | 48–72 | 59.0 | 22–93 |

Entries are additional errors found by the I selector. A shared order uses
one permutation of the eight **positions** throughout. The 40,320 orders
reuse the same data. The last column adds up the minimum and maximum gains
that can be attained separately on each menu. Two different candidates
cannot both be first if both belong to the intersection of the tied sets.
The [calculation](ties.py) enforces this constraint. These bounds allow
hindsight and do not describe an implementable decision rule. They do not
cover different tie rules for the two selectors or a model that changes its
forecasts when the display changes.

The simulated preference for speed is linked by design to a work instruction.
The interval conditions on the fitted table. A perfect answer to a simulated
review says nothing about whether a person wants to be interrupted, how long
a review takes or whether the assistant can spend money.

## Reproduce

From the source directory, Python 3.10 or later can replay all four cells
and check the table, predictions, selections and receipts. The second
command recomputes the display analysis from the recorded comparison.

```console
python -m benchmarks.signals.review --verify --progress
python -m benchmarks.signals.ties --verify
```

## 中文解读

如果只能问用户一次，该确认哪一项报价？第一轮实验同时改了预测和复核对象。这次换用 128 个新开局，
固定 8,192 项预测，也固定 976 次复核的时间。只在选择复核对象时参考早期工单中对时间和费用的取舍。

总共 1,024 个报价时点，周额度剩下两次或更少就不再复核。未复核的 48 次全在第 9 天。
按百万分位表示概率，优先复核最接近 0.5 的报价，并列时取排在前面的一项。

两种规则有 757 次选了同一项。其余 219 次，参考工单的规则单独找出 81 项错误，原规则单独找出 36 项，
两边都找出错误 29 次，都没找到 73 次。最终漏错从 1,608 降到 1,563。每个开局平均少漏 0.352 项，
以整个开局为单位重采样的 95% 区间为 [0.188, 0.523]。51 个开局有改善，58 个持平，19 个变差。

把预测也换成参考工单的版本，同样改变复核对象能多发现 57 项错误。预测本身在首轮少答对 11 项，
在新样本多答对 70 项。两个样本里概率的 Brier 分数都有改善。

事后还检查了并列时先选哪一项。按 8 个位置的全部 40,320 种统一顺序重算，主比较多找出 38 到 62 项。
即便每次都分别挑选最不利的顺序，只要同一次复核的两套规则共用该顺序，总量仍多找出 14 项。
这项检查复用了同一批答案，只改变并列优先级。模拟器预设了偏好关联，复核时总能获得正确答案。
真人是否愿意被问、花多少时间、是否允许代为付款，都需要其他证据。
