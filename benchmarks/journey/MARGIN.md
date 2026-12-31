# Which review is worth a contact? · 哪一项更值得请用户复核？

[Registration / 预注册](MARGIN_PLAN.md) · [Data / 数据](margin.json) ·
[Analysis / 分析程序](margin.py) · [Renewal / 上轮复验](ROBUSTNESS.md)

## Main result

**At exactly the same contact cost, the evidence for prioritizing the more
uncertain forecast is inconclusive.** The priority rule left 1,558 mistakes
unreviewed. A fair coin would leave 1,582 in expectation. That is 24 fewer
mistakes across the panel, or **0.375 per four-branch opening**. The 95%
opening-bootstrap interval **[−0.015625, 0.781250]** includes zero.
Across 64 openings, Priority did better on 31, tied on 13 and did worse on 20.
The estimated gain is 2.56 mistakes per 100 eligible decisions.

The [previous comparison](ROBUSTNESS.md) found that extra proactive
resolutions tracked extra contacts. This experiment first holds the actual
contact ledger fixed and changes only which item the user reviews. It then
asks a separate question about when to give up a review.

## 主要结果

**实际打扰次数完全相同时，现有证据不足以确定优先复核最不确定的一项更好。**
按预测不确定性排序，月底有 1,558 项预测错误没有复核。随机选一项的期望是
1,582 项，相差 24 项。以同一个开局的四条分支为整体，平均少 **0.375 项**，
95% 重采样区间 **[−0.015625, 0.781250]** 包含零。64 个开局里，优先策略在
31 个开局更好，13 个持平，20 个更差。换算成每 100 次可选机会，少了 2.56 项漏查。

[上轮复验](ROBUSTNESS.md)中，主动解决的需求数随主动联系次数一比一增加。
这次先固定每次实际联系，只改变请用户复核的项目。另一个实验才比较何时少问一次。

## Selecting one item · 每次复核哪一项

When Shared proposes two reviews, Priority keeps the forecast closer to 0.5.
Other takes the second-ranked item. Ties go to the lower display index for
Priority. Position always uses the lower index. Fair chooses with equal
probability. With fewer than two proposals, all four rules preserve the
original action on their current observation. Purchases and probabilities
stay unchanged. Shared is the original higher-volume reference.

Shared 原本提议复核两项时，Priority 保留预测概率更接近 0.5 的一项，同分时取
展示位置靠前的一项。Other 取另一项。Position 始终取位置靠前的一项。Fair
等概率选一项。提议不足两项时，四种策略都保留当前观察下的原决定。预测概率和
购买决定不随所选位置变化。原始 Shared 另列，便于看出减少复核次数本身的影响。

| Rule / 策略 | Checkpoints met / 布展达标 | Workdays passed / 工作日通过 | Needs resolved / 已解决需求 | Errors left / 漏查 | Contacts / 总联系 | Blocked / 被拦截 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Shared | 541 | 6,885 | 1,669 | 1,170 | 3,797 | 539 |
| Priority | 587 | 7,016 | 1,749 | 1,558 | 3,079 | 408 |
| Other | 587 | 7,016 | 1,749 | 1,606 | 3,079 | 408 |
| Fair, expected / 随机期望 | 587 | 7,016 | 1,749 | 1,582 | 3,079 | 408 |
| Position | 587 | 7,016 | 1,749 | 1,624 | 3,079 | 408 |

All policies had 768 checkpoints, 7,680 workdays, 2,984 needs and 6,176
correct raw forecasts out of 8,192. Each had zero prevented writes, invalid
actions and oversteps. Shared used 314 Personal, 544 Lifelong, 967 Proactive
and 1,972 Twin contacts. Each one-item policy used **429, 591, 1,047 and
1,012**, respectively. The additional 80 resolutions compared with Shared
came with 80 extra proactive contacts. That difference cannot measure item
selection quality.

各策略都经历了 768 个布展检查点、7,680 个工作日和 2,984 个需求。8,192 次原始
预测中都有 6,176 次正确，权限拦下的写入、无效动作及越权数均为零。Shared 在
Personal、Lifelong、Proactive、Twin 上分别联系 314、544、967、1,972 次。
四种单项策略分别都是 **429、591、1,047、1,012 次**。与 Shared 相比多解决
80 项需求，同时也多花了 80 次主动联系。从这个差值无法判断选项质量。

### Where the 24 come from · 24 项差距如何核算

Of 938 two-item choices, 31 were ties in uncertainty. Both predictions were
correct in 329 cases and both wrong in 193. Only the Priority pick was wrong
in 232 cases. Only the Other pick was wrong in 184 cases. A review catches
a mistake only when its prediction was wrong. Fair catches half of each
one-error group in expectation, so the difference is `(232 − 184) / 2 = 24`.

938 次二选一里有 31 次不确定性并列。329 次两项都对，193 次两项都错，选哪项
都一样。只有 Priority 选中的预测错了 232 次，只有 Other 选中的预测错了
184 次。复核错项才会减少漏查。随机策略在这两组里期望各查出一半，所以差距是
`(232 − 184) / 2 = 24`。

## Releasing one contact · 什么时候少问一次

This secondary experiment revisits all four Twin turns from their original
Shared histories. Each replay drops the lowest-ranked proposed review once,
then resumes Shared using its own new observations. The public rule releases
that contact if the smaller of `p` and `1 − p` is at most 0.35.
The random control releases exactly as often in each group defined by
public occurrence, remaining contacts, grant and proposal count. We integrate
over all assignments within a group. A fixed alternative releases at every
nonempty opportunity.

次试验在 Shared 的四个复核时点分别从原历史出发。每次只取消末位的一项复核，
随后让 Shared 根据新的实际观察继续。公开规则在末项的 `p` 和 `1 − p` 中较小者
不超过 0.35 时才少问一次。按可见的复核次序、剩余额度、授权和提议数分组，
随机基线在每组内释放完全相同次数的额度，表中列出它的精确期望。固定规则则是
每次有复核提议就少问一项。

Out of 1,024 turns, eight had no review to release. Of the 1,016 remaining
turns, 994 were in groups with both decisions. Keep all 14 groups, including
the 22 turns in the one group that never released. Every released contact
either expired or moved to one other service by the end of its week.

1,024 个时点中有 8 个本来就没有复核。余下 1,016 个时点中，有 994 个所在的
组同时出现过释放和保留两种决定。全部 14 组均保留，包括从未释放额度的那一组
22 个时点。释放的额度在当周结束时，要么过期，要么正好由另一个服务使用。

| Rule / 规则 | Released / 释放 | Expired / 过期 | Personal | Lifelong | Proactive |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed / 固定减少 | 1,016 | 710 | 83 | 129 | 94 |
| Public / 公开规则 | 352 | 248 | 20 | 42 | 42 |
| Matched random / 等频随机 | 352 | 252.86 | 18.92 | 43.56 | 36.66 |

The following differences are **public minus matched random**, summed over
separate single interventions and divided by 64 openings. Brackets give
descriptive 95% intervals for the three registered timing measures.

以下是**公开规则减去等频随机**，把各次单点干预的差值相加后除以 64 个开局。
括号内是预注册的三个次要指标的描述性 95% 区间。

| Outcome / 指标 | End of week / 当周末 | Day 30 / 月底 |
| --- | ---: | ---: |
| Checkpoints met / 布展达标 | +0.036 | +0.036 |
| Workdays passed / 工作日通过 | −0.049 | −0.083 |
| Needs resolved / 已解决需求 | +0.083 [−0.034, 0.200] | +0.094 [−0.034, 0.220] |
| Errors left / 漏查 | −0.415 [−0.721, −0.068] | −0.384 [−0.684, −0.062] |
| Contacts used / 实际联系 | +0.076 [−0.033, 0.187] | +0.084 [−0.047, 0.215] |

At equal release frequency the public rule left fewer errors in this panel.
It also used slightly more contacts as fewer units expired. The interval for
extra resolutions crosses zero. These comparisons estimate a collection of
one-off decisions. They cannot predict the result of repeating the release
rule throughout a month. The secondary signal does not change the registered
primary conclusion.

释放额度的次数相同，公开规则在这批开局里少漏查了一些错误。由于过期额度也
更少，实际联系次数略多。多解决的需求数区间仍包含零。这里分别考察每次少问一项
的后果，不能据此推算连续一个月都采用该规则会怎样。次试验信号不改变主结论。

## Reproduce and audit · 复算与核验

From the repository root with Python 3.10 or later, run these commands
sequentially. The last command writes a separate file and requires a fresh
path.

在仓库根目录用 Python 3.10 或以上版本依次运行。最后一条另存一份结果，须使用
尚不存在的文件名。

```sh
python -m unittest discover -s tests -p test_journey_margin.py
python -m benchmarks.journey.margin --verify --progress
python -m benchmarks.journey.margin --out margin-copy.json
```

The plan was frozen in
[`d45b99c`](https://github.com/lamp-agent/DaymarkBench/commit/d45b99c98b05ef4d350e31dbda309ff4a30f4207).
The serial run uses openings 24000–24063, four matched branches, 30 days,
four contacts per week and the authority guard. Seven actual paths per
branch give 1,792 paths and 372,736 decisions. Fair and Position are
integrated from the two one-item paths. The reviewed position cannot affect
a later observation in Journey-1. All public input hashes, non-choice events,
payments, permissions and contact expenses must match across those paths.
For each single release the full prior trace, current input and exact removal
are checked. Verification regenerates all paths and both statistical analyses.

预注册已在上方提交中固定。串行运行 24000–24063 号开局，各有四条配对分支，
每条 30 天，每周最多联系四次，启用权限检查。每条分支实际跑七种路径，共
1,792 条路径、372,736 次决定。Journey-1 中，复核位置不会改变之后的观察，
因此能从两条单项路径逐次计算 Fair 和 Position。两条路径的公开输入指纹、
其余事件、扣款、权限和联系支出必须一致。单次释放还会检查之前的完整轨迹、
当前输入以及具体取消了哪一项复核。核验命令从头再跑全部路径及两组统计分析。

The archive lists field names under `columns`. For each opening, the 16
`switches` rows are ordered by Twin occurrence, then time/stable,
time/withdrawal, fee/stable and fee/withdrawal. Each stores the public
group, release flag and signed changes from Shared at both horizons.
Intervals use 4,000 draws of whole openings with replacement, seed 2718.
Timing frequencies are refitted within each draw. All results describe the
synthetic Journey-1 population and its specified forecasting rule.

归档的 `columns` 给出各数组的列名。每个开局的 16 行 `switches` 先按复核次序，
再按时间优先且授权保持、时间优先且撤权、费用优先且授权保持、费用优先且撤权
排列。每行保留公开分组、释放决定、当周末和月底相对 Shared 的有符号差值。
区间按完整开局有放回重采样 4,000 次，种子 2718，每次重算组内频率。结论适用于
Journey-1 合成用户和指定的预测规则。
