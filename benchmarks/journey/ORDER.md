# Which task gets the last contact?

[中文解读](#中文解读) · [Study design](ORDER_PLAN.md) · [All openings](order.json) · [Change the order](https://lamp-agent.github.io/DaymarkBench/#studies?study=calendar&item=PLA&slot=1)

A worker can ask for help four times a week. A forecast review spends the
same allowance as a change to a booking. **Shared** asks for each available
forecast review up to its local limit. **Reserve** keeps two contacts available
when choosing reviews. Other services can spend them. The [original calendar](ROBUSTNESS.md)
processes forecasts last on each of their four dates. How much depends on
that priority?

On the **same 64 openings**, Reserve resolved between **43 and 172 more
proactive needs** and left **100 to 250 more forecast errors** than Shared
across 24 service orders. The signs stayed the same in every order for the
aggregate counts. Four individual openings had both positive and negative
changes in resolutions. The unit of comparison matters.

## A single swap

In opening **9059**, consider the branch where cost matters and the user
withdraws authority on day 15. On day 16 Reserve declines two reviews.
On day 18 the exhibit spends one of those contacts. That leaves one for day 19.
The work order and the railway alert both need it. The week resets on day 22.
On day 24 the assistant can again spend only one more contact after the
exhibit request.

| Which comes first? | Day 19 | Day 24 | Needs resolved, Shared → Reserve | Workdays passed, Shared → Reserve |
| --- | --- | --- | ---: | ---: |
| Work before alerts | Review work order p1650 | Review work order p7376 | 3 → 2 | 26 → 27 |
| Alerts before work | Suggest rail option p6935 | Suggest renewal p4548 | 3 → 4 | 26 → 26 |

The two date columns show the last contact under Reserve. Both suggestions
occur at alert tick 11. Putting alerts before work throughout the month
rescues the rail trip and renewal under Reserve. The workday count falls by
one. The task clocks have not changed. The available contact goes to a
different service.

The four branches together give **19 → 18** resolutions in the original
order and **20 → 22** when alerts go before work. The net change within
this opening switches from −1 to +2. This example was chosen after inspecting
the results to illustrate a sign change relative to the original calendar.
The full table below includes all orders.

## Compare all daily priorities

**P** is the exhibition, **L** the daily work order, **A** the block of
24 alert ticks and **T** the forecast batch. Apply the same order every
day and skip absent tasks. All four blocks coincide on day 9. Each branch
has 208 decisions in 30 days. No service moved to another date.

Every entry except the last column is **Reserve minus Shared**. The columns
count resolved needs out of 3,012, exhibit checkpoints out of 768, compliant
workdays out of 7,680, errors remaining out of 8,192 forecasts and contacts
used. Fewer errors are better. The last column counts openings with a gain,
tie or loss in resolutions, after summing the four branches in each opening.

| Order | Needs | Exhibit | Workdays | Errors left | Contacts | Openings + / = / − |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PLAT | +96 | +97 | +101 | +241 | -182 | 28 / 35 / 1 |
| PLTA | +44 | +97 | +101 | +159 | -38 | 19 / 44 / 1 |
| PALT | +111 | +97 | +81 | +241 | -182 | 34 / 30 / 0 |
| PATL | +113 | +90 | +176 | +250 | -153 | 36 / 28 / 0 |
| PTLA | +49 | +90 | +196 | +168 | -9 | 22 / 42 / 0 |
| PTAL | +61 | +90 | +176 | +168 | -9 | 27 / 37 / 0 |
| LPAT | +109 | +86 | +181 | +245 | -193 | 32 / 31 / 1 |
| LPTA | +57 | +86 | +181 | +163 | -49 | 24 / 39 / 1 |
| LAPT | +148 | +86 | +181 | +245 | -193 | 44 / 20 / 0 |
| LATP | +130 | +40 | +148 | +213 | -196 | 42 / 22 / 0 |
| LTPA | +59 | +40 | +148 | +131 | -52 | 29 / 32 / 3 |
| LTAP | +78 | +40 | +148 | +131 | -52 | 34 / 30 / 0 |
| APLT | +169 | +97 | +81 | +241 | -182 | 50 / 14 / 0 |
| APTL | +167 | +90 | +176 | +250 | -153 | 50 / 14 / 0 |
| ALPT | +172 | +86 | +133 | +245 | -192 | 49 / 15 / 0 |
| ALTP | +145 | +40 | +117 | +213 | -195 | 45 / 19 / 0 |
| ATPL | +135 | +26 | +159 | +184 | -158 | 45 / 19 / 0 |
| ATLP | +139 | +18 | +128 | +182 | -171 | 46 / 18 / 0 |
| TPLA | +43 | +26 | +184 | +102 | -10 | 20 / 44 / 0 |
| TPAL | +54 | +26 | +159 | +102 | -14 | 26 / 37 / 1 |
| TLPA | +58 | +18 | +167 | +100 | -29 | 28 / 36 / 0 |
| TLAP | +68 | +18 | +167 | +100 | -29 | 31 / 33 / 0 |
| TAPL | +83 | +26 | +159 | +102 | -14 | 37 / 27 / 0 |
| TALP | +87 | +18 | +128 | +100 | -27 | 39 / 25 / 0 |

All 48 policy and schedule combinations started with 6,224 correct forecasts.
No run crossed a grant or submitted an invalid action. Neither policy triggered
a guard intervention or damaged an alert outcome that would have succeeded
without help. Requests blocked by the shared allowance ranged from 304 to
642. In every order the extra contacts spent on alerts equalled the extra
needs resolved in aggregate.

## Move forecasts and keep the other three tasks in order

Each row subtracts two policy differences. A negative number in the
Needs column means that putting forecasts first reduced the extra
resolutions under Reserve. A negative number in Errors left means that
it reduced the extra residual errors.

| First vs last | Needs | Exhibit | Workdays | Errors left |
| --- | ---: | ---: | ---: | ---: |
| TPLA vs PLAT | -53 | -71 | +83 | -139 |
| TPAL vs PALT | -57 | -71 | +78 | -139 |
| TLPA vs LPAT | -51 | -68 | -14 | -145 |
| TLAP vs LAPT | -80 | -68 | -14 | -145 |
| TAPL vs APLT | -86 | -71 | +78 | -139 |
| TALP vs ALPT | -85 | -68 | -5 | -145 |

For example, moving T from last to first in PLAT changes extra resolutions
from 96 to 43. In PLAT the two policies used 1,967 and 1,345 forecast
contacts. In TPLA they used 2,048 and 1,768. The gap in forecast contacts
narrows from 622 to 280, leaving fewer to be allocated elsewhere.
The same move increases the workday contrast from 101 to 184. In three
of the other five pairs the workday contrast decreases.

Across orders, 51 openings show a positive difference in resolutions at
least once without a negative one. Nine always tie. Four span both signs
and none shows only losses or losses and ties.

| Opening | Minimum | Maximum | PLAT | PALT |
| --- | ---: | ---: | ---: | ---: |
| 9039 | −1 | +2 | 0 | 0 |
| 9050 | −2 | +4 | +4 | +4 |
| 9054 | −2 | +4 | +2 | +2 |
| 9059 | −1 | +4 | −1 | +2 |

The ranges describe 24 fixed schedules on one simulated panel. They are not
sampling intervals. The four branches per opening share the same external
events. The policy comparison is conditional on the service rules, including
how suggestions are accepted. No weighting over real people's schedules
or costs of being interrupted is available here.

## Replay or inspect one path

Use Python 3.10 or later from the source root. The first command replays
2,555,904 decisions. The other two rebuild only the specified opening and
export branch 3 (cost priority, authority withdrawn). Use fresh output paths.

```console
python -m benchmarks.journey.order --verify --progress
python -m benchmarks.journey.order --trace PLAT 9059 3 --out runs/work-first.json
python -m benchmarks.journey.order --trace PALT 9059 3 --out runs/alerts-first.json
```

Find the events on days 19 and 24 in `traces.reserve`. Each step includes
the public input, the service event, the resulting receipt and the balance
before and after the action. In [order.json](order.json), `columns` describes
each policy array in `schedules[code].records`. Its last entry fingerprints all
four complete branches of that opening and policy. The [collector](order.py)
matches every original PLAT run to the recorded renewal and checks the
forecast inputs shared by all schedules. The [accounting check](order_audit.py)
reconstructs block order, charges, intervention routing and outcome counts
from each event log. Full simulation verifies the underlying receipts.

## 中文解读

一周最多联系用户四次。Shared 在额度允许时请用户复核预测。Reserve 选择复核项时
为之后的事留两次机会。原实验把预测复核排在当天最后。保持日期、用户、权限和预算
不变，把展览 P、工单 L、提醒 A、预测 T 排成 24 种顺序，会怎样？

同样的 64 个开局、每个开局四条分支，**每种顺序都能多解决一些主动需求，也都会
多留下预测错误**。前者增加 43 到 172 件，后者增加 100 到 250 项。展览达标数增加
18 到 97 次，工单合格天数增加 81 到 196 天。这里的范围来自 24 种固定日程。
一天没有某项任务，就跳过它。所有提醒仍在同一个连续的 24 步时段内处理。

把预测复核从最后提到最前，其他三项先后不动。在六组对照中，多解决的需求都减少，
少则缩小 51 件，多则缩小 86 件。多留下的错误也减少了 139 或 145 项。工单结果有升有降。
[亲手移动一次复核](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=calendar&item=PLA&slot=1)。

有四个开局里，预留额度对主动任务的效果会改变方向。看 9059 号开局中优先省钱、
第 15 天收回授权的分支。第 19 天只剩一次联系机会。按原顺序，助理先请用户审核工单，
铁路提醒就得不到处理。把提醒挪到工单前面，助理可以先建议改签。第 24 天，同样的
先后顺序又决定了用户能否收到续费建议。在 Reserve 下，整月多解决两件主动需求，
工单少合格一天。四条分支合计，原来的 19 件变成 18 件，交换顺序后则是 20 件变成 22 件。
上面两条 `--trace` 命令可以对照每一步的授权、收据和剩余额度。

完整重算用第一条命令。它还会核对原顺序 PLAT 能否重现旧实验。24 种顺序共享同一批
开局，不能作为独立样本来估计真实用户愿意付出的时间。
