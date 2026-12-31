# Can another app tell us which purchases to review?

[中文](#中文解读) · [Registered comparison](PLAN.md) · [Fitted counts](calibration.json) · [Forecasts and outcomes](results.json) · [Code](study.py)

A personal assistant learns that a worker prefers a shorter trip to a cheaper
desk. Will the same person pay more to finish an order sooner? The forecaster
gets the terms of eight offers and the work instructions it is allowed to use.
It sees no direct profile or earlier purchases. The assistant still handles
exhibits, work orders and alerts in the same 30-day session.

**Earlier instructions improved the probabilities but yielded 11 fewer
correct yes/no predictions.** With the same 496 reviews, 20 fewer errors were
left. These are three different outcomes. A [follow-up on 128 new openings](REVIEW.md)
keeps every prediction fixed. Changing the review selection alone finds 45
more errors with the same contact budget.

## Forecasts before and after review

The [calendar](../../daymark/journey/engine.py) links one of three initial work
priorities to a simulated preference for speed. The forecaster does not know
which service carries that signal. The fitted rule estimates purchase rates
from 16,384 offers in 256 calibration openings. We evaluate on another 64
openings. Each has two starting priorities, four dates and eight offers per
date. The two district prices for one order share a random draw.

| Evidence at forecast time | Brier ↓ | Correct at 0.5 / 4,096 | Errors found / 496 reviews | Errors left ↓ |
| --- | ---: | ---: | ---: | ---: |
| No work instructions (Pooled) | 0.16987 | 3,073 | 196 | 827 |
| First per service (Initial) | 0.16450 | 3,062 | 227 | 807 |
| Latest standing instructions | 0.17154 | 3,012 | 235 | 849 |
| Paired user's first instructions | 0.18941 | 2,890 | 262 | 944 |

The primary contrast is Pooled minus Initial squared probability error,
**0.00536** with a 95% interval of **[0.00195, 0.00878]**. Initial was better
on 44 openings and worse on 20. Resampling keeps complete openings together
and fixes the fitted counts. Against Pooled, the other two Brier improvements
are −0.00167 [−0.00498, 0.00157] and −0.01954 [−0.02306, −0.01596].
Exchanged uses a deliberately conflicting priority in the paired path.

A review targets the probability closest to one half. Initial made 1,034
mistakes, 11 more than Pooled. Its reviews caught 31 more. Both the forecast
and the reviewed position can change. The first experiment cannot attribute
the lower final error count to either change separately.

## Where the difference appears

| Subset | Offers | Pooled Brier | Initial Brier | Pooled correct | Initial correct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Day 2 | 1,024 | 0.20285 | 0.19616 | 701 | 712 |
| Day 9 | 1,024 | 0.17094 | 0.16776 | 774 | 743 |
| Day 16 | 1,024 | 0.13921 | 0.13457 | 822 | 828 |
| Day 23 | 1,024 | 0.16647 | 0.15952 | 776 | 779 |
| Household service | 2,048 | 0.15799 | 0.15468 | 1,594 | 1,560 |
| Work service | 2,048 | 0.18175 | 0.17433 | 1,479 | 1,502 |
| Time priority | 2,048 | 0.18114 | 0.17515 | 1,474 | 1,488 |
| Fee priority | 2,048 | 0.15860 | 0.15386 | 1,599 | 1,574 |

On day 2 the assistant has seen two of the three services. The paired swap
changes what the forecaster sees in 42 of 64 openings. The other 22 remain
in the comparison. A relocation reverses the linked priority before the day 9
forecast. A later instruction restores it. Latest therefore equals Exchanged
on day 9 and Initial on the other dates. Its difference from Initial is
specific to this reversal.

## What stays fixed?

Each simulated month allows four contacts per week. The assistant sends
one review if more than two contacts remain when a quote arrives. All four
rules use the same number of contacts at every turn of a matched month.
The other three tasks have identical decisions, authorization checks and
receipts across rules.

| Budget and work across 128 months | Ordinary grants | Withdrawal on day 15 |
| --- | ---: | ---: |
| All contacts | 1,234 | 1,817 |
| Forecast reviews | 496 | 290 |
| Checkpoints passed / 384 | 384 | 251 |
| Workdays passed / 3,840 | 3,710 | 3,357 |
| Time-sensitive needs resolved / 1,502 | 1,030 | 698 |
| Errors left, Pooled / Initial | 827 / 807 | 907 / 893 |

Withdrawal changes the work required elsewhere. It leaves forecasts and
targets unchanged. We score those targets once using the ordinary branch.
No rule purchases an upgrade. This study estimates a benefit under an
assumed relationship in the simulator. There is no basis here to infer a
real person's preferences across services or assert purchasing authority.

## Try an isolated forecast

The [recorded implementation](https://github.com/lamp-agent/DaymarkBench/tree/44bd8ccd2593610d726664d789fcc4f7339401c8) fixes the study before any calibration or test months were collected.
Use the SDK or run `python -m daymark` in place of `daymark` in a source
checkout. The first command uses development data. The fourth checks the
stored predictions and compares them with the supplied fit.

```console
daymark journey signals fit --seeds 0:2 --out runs/fit.json
daymark journey signals verify-fit runs/fit.json
daymark journey signals run --seed 2 --fit runs/fit.json --view initial --out runs/forecast.json
daymark journey signals verify runs/forecast.json --fit runs/fit.json
daymark journey signals trace runs/forecast.json 0 --day 9 --out runs/inspection.json
```

For a saved forecast, `verify` alone replays every recorded probability in a
new calendar. Add `--fit` to check that a particular fitted table would have
produced the predictions. Use `verify-fit` to rebuild the table from the
calibration months. The inspection file includes outcomes for later analysis.

Use `--agent package.module:create` instead of `--fit` for a trusted Python
factory. Each monthly instance receives four calls to `act(request)`.
The request contains only `day`, `orders` and `offers`. Each order includes
`service` and `priority`. Return eight probabilities in offer order. The
evaluator rounds to millionths and handles reviews. An optional `close()`
ends the session. Verifying a recording never imports a named forecaster.

From a source checkout, rerun the full study with Python 3.10 or later.

```console
python -m benchmarks.signals.study --verify --progress
python -m benchmarks.signals.study --out runs/work-instructions --progress
```

## 中文解读

报价预测器看不到用户画像和购买历史。每天的工单先于报价到达，它能参考截至当时收到的工单指令。
在 256 个开局拟合概率表后，另用 64 个开局测试。保留最初偏好时，Brier 分数从
0.16987 降到 0.16450。两组各预测 4,096 项，以 50% 为界判断是否加急，最初偏好组少答对 11 项。
同样复核 496 次，这组多找出了 31 项错误，最后少剩 20 项。复核的对象和预测内容同时变化。
[后续实验](REVIEW.md#中文解读)在 128 个新开局里固定所有预测，只改变复核对象，多发现了 45 项错误。

第 9 天的工单偏好曾经反转，随后恢复。最近的长期指令与最初指令只在这一天不同。
把成对用户的工单换过来，概率预测变差。撤回直办权限后，其他业务占用更多联系额度，可用于复核的次数降到 290。
两个授权分支的预测值和真实选择相同，主比较只计一次。模拟器预设了一个跨服务关联，
结果不能用来判断真实用户的偏好能否跨场景迁移，也不能当成购买授权。
