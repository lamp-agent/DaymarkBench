# When is older history useful? · 什么时候应该保留旧选择？

[Study plan](TRADEOFFS_PLAN.md) · [Results](tradeoffs.json) · [Simulator](../../daymark/lifelong/tradeoffs.py) · [Analysis](tradeoffs.py)

A commuter needs a desk that covers the full shift and has enough screens.
The price of saving a minute of travel changes from 5 to 95 cents, or the
reverse. An assistant learns only one past choice per week, the next day.
It forecasts a desk each day without booking it.

All three rules infer the same quantity from the same feedback. They differ
only in which answers they keep. **Recent** uses the last eight, **All** uses
every answer so far and **Frozen** uses the first eight. The original
[Lifelong calendar](README.md) changes a standing priority in a single step.
This separate forecast task can also change it a little each day.

## The advantage reverses on stable paths

On the gradual change, Recent makes **7,015 more correct forecasts** than All.
On the stable profile it makes **507 fewer**. Each cell below uses 23,040
forecasts across the same 64 openings, two directions and 180 days.
The main window starts on the unannounced change date. The stable profile
uses the same calendar dates. The gradual change takes 120 days, followed by
60 days at the new value. In the return profile, the reversal begins on day
150 relative to the start.

| Profile | Recent | All | Frozen | Recent − All, percentage points [95% interval] | Openings ahead / tied / behind |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gradual, primary | 18,847 | 11,832 | 9,408 | +30.45 [29.28, 31.56] | 64 / 0 / 0 |
| Stable | 22,058 | 22,565 | 21,912 | −2.20 [−2.53, −1.88] | 1 / 2 / 61 |
| Sudden | 18,944 | 10,171 | 9,553 | +38.08 [37.02, 39.08] | 64 / 0 / 0 |
| Change then return | 18,614 | 12,213 | 9,686 | +27.78 [26.61, 28.90] | 64 / 0 / 0 |

Intervals resample **openings** 4,000 times, retaining the eight paths per
opening together. Subtracting the stable difference from the gradual
difference gives +32.65 points [31.45, 33.77]. This is a comparison of fixed
rules in a simulator. An eight-answer window can discard useful evidence.
The best history length for a person is unknown.

## Where the forecasts differ

| Gradual change | Recent | All | Frozen |
| --- | ---: | ---: | ---: |
| Rising value, out of 11,520 | 9,529 | 5,807 | 3,995 |
| Falling value, out of 11,520 | 9,318 | 6,025 | 5,413 |
| First 120 days, out of 15,360 | 12,025 | 9,115 | 8,269 |
| Next 60 days, out of 7,680 | 6,822 | 2,717 | 1,139 |
| Whole year, out of 46,720 | 40,663 | 29,896 | 19,059 |
| Excess generalized cost over 180 days, cents | 587,910 | 4,174,624.75 | 7,044,013.50 |
| Reached a 12-of-14 streak after the change, out of 128 | 128 | 26 | 0 |
| Median days to the start of that streak, only if reached | 0 | 23.5 | — |

The last two rows use windows fully inside the 60 days after the ramp.
A qualifying streak can occur by chance. The cost combines money and travel
under the hidden simulated value of time. No money was spent. On the return
profile during the 120-day reversal, Recent, All and Frozen match 12,052,
10,555 and 8,268 of 15,360 choices respectively. No rule made an invalid
forecast. The [archive](tradeoffs.json) includes all four profiles, time
windows, excess costs in units of 1/120 cent, directions and paired counts.

## Inspect a decision

Use Python 3.10+ and a fresh directory. The first three commands also work
with the installed SDK. The last command uses the source checkout.

```console
daymark lifelong tradeoffs run --agent recent --seed 45000 --out runs/recent.json
daymark lifelong tradeoffs verify runs/recent.json
daymark lifelong tradeoffs trace runs/recent.json 2 --day 8 --out runs/eighth.json
python -m benchmarks.lifelong.tradeoffs --verify
```

Day 8 brings the first feedback, about day 7. Today's shift requires two
screens, so the four-minute commute with one screen is infeasible. Provider
`p3` covers 11–16. Its five hours at 305 cents, plus 69 cents and 23 minutes
at 5 cents per minute, cost 1,709 cents in the simulator. That is the
minimum. The trace includes the hidden objective for inspection after the
run. Give an agent only the observation during a run.

## 中文解读

模拟用户每周只反馈一次工位选择，次日才告知。三种策略使用同一估计方法，分别参考最近八条、全部历史或最初八条回答。
正式组在 64 个开局中分别模拟两个变化方向和四种情形，每条路径完整运行 365 天。
主比较从隐藏的起始日算起，取 120 天渐变期和随后 60 天，合计每种策略 23,040 次预测。

偏好逐步变化时，最近八条比全部历史多答对 7,015 次，64 个开局都受益。
偏好稳定时，同样的做法少答对 507 次。两组按开局配对计算，区间保留同一开局的所有分支。
表中成本把通勤与费用按模拟用户当日权重折算。连续 14 天至少预测正确 12 天的等待时间，
只在达到门槛的路径上计算中位数。实际收到多少条历史、能否分辨用户偏好已经改变，都会影响窗口选择。
这组实验只预测选择，没有代用户下单。
