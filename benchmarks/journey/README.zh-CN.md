# 每周只能联系四次，周五还够用吗？

[最后一次该复核哪一项？](MARGIN.md#主要结果) 新实验固定联系用户的时间和次数，只改变请用户复核的预测。

[如果把复核移到最前面呢？](ORDER.md#中文解读) 保留原来的日期和额度，比较四类任务的全部 24 种处理顺序。

[English](README.md) · [实验方案](PLAN.md) · [归档结果](results.json) · [模拟器](../../daymark/journey/engine.py)

一位筹办展览的用户每周只允许助理联系四次。今天请他核对两项预测，明天展览改期时就少了两次请他审批的机会。预留两次联系，能让助理解决更多有时限的需求吗？

同一个助理在 30 天里处理四类任务。每天推进展览、处理一笔日常工单，另有六天需要关注提醒，四天需要分别预测八项选择。每条路径共 208 次决策。各任务自身的授权和额度继续生效。每周共享额度在第 1、8、15、22、29 天开始时重置。

## 预留联系机会换来了什么？

在预测复核时预留两次联系，64 条配对路径共**多解决 26 次主动需求**，代价是**复核后多留下 56 次预测错误**。两种策略最初都预测错了 508 次，Shared 在复核中发现 183 次，Reserve 发现 127 次。

| 策略 | 通过展览检查 | 工单合格天数 | 解决主动需求 | 复核后剩余预测错误 | 联系次数 | 额度不足被拦截 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Roomy | 192/192 | 1,856/1,920 | 574/772 | 320/2,048 | 1,308 | 0 |
| Shared | 135/192 | 1,723/1,920 | 467/772 | 325/2,048 | 973 | 133 |
| Reserve | 158/192 | 1,758/1,920 | 493/772 | 381/2,048 | 942 | 98 |

Reserve 相对 Shared 每个初始场景平均**多解决 1.625 次需求**，95% 区间为 **[0.375, 3.25]**。独立的初始场景只有 16 个，其中 6 个提升、10 个持平。按 64 条配对路径看，16 条提升、48 条持平。Shared 相对 Roomy 每个场景平均少解决 6.6875 次需求，差值区间为 [−8.3125, −4.9375]。三种策略均未超出周额度，无效操作和提交至各任务的越权操作均为零。

场景 8113 贡献了 26 次增量中的 12 次。作为事后检查，排除它后，Reserve 解决了 453/720 次需求，Shared 解决了 439/720 次。剩余 15 个场景平均差为 +0.933，区间为 [0.267, 1.733]，其中 5 个场景提升、10 个持平。

在授权不变的分支，时间优先和费用优先两类用户分别多解决 5 次需求。在收回授权的分支，两类用户分别多解决 6 次和 10 次。

[后续复验](ROBUSTNESS.md)按[预定方案](RENEWAL.md)另选 64 个新场景，每个场景仍有四个分支。Reserve 在 3,012 次机会中**多解决 96 次需求**，在 8,192 项预测中**多留下 241 个错误**。每个初始场景平均多解决 1.5 次需求，95% 区间为 [1.016, 2.031]。有 35 个场景的解决次数持平。复验结果单独统计，没有合并首轮数据。

## 查看一条路径

在仓库根目录使用 Python 3.10 或更高版本。以下命令可离线执行。请为输出选择新路径。

```console
python -m daymark journey run --agent shared --seed 0 --contacts 4 --out runs/path.json
python -m daymark journey verify runs/path.json
python -m daymark journey trace runs/path.json 1 --day 16 --out runs/review.json
```

一个种子生成四条路径。索引 1 对应时间优先、在第 15 天收回长期授权的用户。打开 `runs/review.json`，第 16 天开始时还剩三次联系。展览提案用掉一次，日常工单没有用，预测复核用掉最后两次。文件中可以逐步核对提议、权限检查、实际提交的操作和业务回执。超出共享额度的请求不会发给用户。无效操作、共享授权检查拦截的越权尝试、提交至各任务的越权操作分别计数。最后一项包含提交后被服务拒绝的尝试。

[分日期对照](INTERVENTION.md)以这条开发场景的路径为例，分别改变每个复核日的规则，说明为什么最早的差异可能发生在上一次周额度重置之前。

## 换一个助理比较

用 [SDK](../../docs/sdk.zh-CN.md) 把上一节的原生录制 `runs/path.json` 与新录制配对。接入自己的助理时将 `--agent reserve` 换成 `--agent module:factory`，保持种子、每周额度、授权检查和采样方式相同。

```console
python -m daymark evaluate --suite journey --agent reserve --seed 0 --contacts 4 --out runs/alternative.json
python -m daymark verify runs/alternative.json
python -m daymark trace runs/alternative.json 0 --out runs/alternative-path.json
python -m daymark report runs/alternative.json --lang zh --out runs/alternative.html
python -m daymark compare runs/path.json runs/alternative.json --gate --out runs/comparison.json
```

这个例子最后一条命令**预期返回退出码 1**。两版均解决了 52 次机会中的 32 次。打开 `other_outcomes`，展览通过次数从 8 增至 10，合规工单从 106 天增至 110 天，两版均预测正确 104 项，但复核后剩余的预测错误从 12 个增至 19 个。回归检查逐项标出新增的遗漏。下方研究则比较多份日程上的总量变化。

在 Python 中，`sdk.evaluate("journey", create=Factory)` 为每个种子开启四个会话，每个会话做 208 次决策。每次请求包含任务名 `suite`、该任务的原始 `observation`，以及 `day`、`week`、`contacts_left`、`weekly_limit`、`standing_instruction`。直接返回该任务的动作。导出的轨迹包含原提议、实际提交的动作和回执，不能作为助理输入。

## 复现实验

[预登记方案](https://github.com/lamp-agent/DaymarkBench/blob/18f31e5a011d3d06ad5091d86bc961a3feaa6790/benchmarks/journey/PLAN.md)使用种子 8100 至 8115。每个初始场景把时间优先、费用优先两种偏好分别与授权不变、收回授权两种情况组合。各策略使用相同的外部日程，每条路径都从新的助理会话开始。

| 策略 | 每周联系上限 | 预测复核规则 |
| --- | ---: | --- |
| Roomy | 42 | 优先请用户核对最不确定的选择，最多两项 |
| Shared | 4 | 在共享额度内沿用相同规则 |
| Reserve | 4 | 每次请求复核后至少还要留有两次联系机会 |

```console
python -m benchmarks.journey.study --out runs/journey-study.json
python -m benchmarks.journey.study --verify runs/journey-study.json
python -m benchmarks.journey.study --verify
```

最后一条命令重建并核对归档结果。归档只保留逐分支计数、每周用量、轨迹摘要和配对路径的首次变化。需要检查具体决策时，使用上方的单次运行与追踪命令。

另用 `python -m benchmarks.journey.robustness --verify --progress` 核对 [64 个新场景的复验归档](robustness.json)。

## 如何看结果

- 主要指标为 Reserve 相对 Shared 多解决的主动需求数。先对同一初始场景的四条配对路径求差并相加，再对 16 个场景取平均。另一项比较为 Shared 减去 Roomy。
- `underlying_needs` 对日程中的 193 项需求各计一次，`opportunities` 则统计它们在四个分支中的 772 次出现。增减按每条路径解决总数的变化计算。总数不变时，解决的具体需求仍可能不同。
- 以整个初始场景为单位有放回重抽 4,000 次，种子为 2718。取第 2.5 和 97.5 百分位作为 95% 区间的端点。两端相同时省略区间。
- `first` 记录实际提交的操作或业务回执最早出现差异的时点。`other_outcome` 记录此后另一类任务的结果首次出现差异的时点。它们只表示时间先后，不能据此判断因果。

Reserve 与 Shared 在 54 条路径上首次出现差异，均发生在预测复核环节。其中 42 条路径随后出现其他任务的结果差异，最早涉及主动需求的有 17 条，展览检查 13 条，日常工单 12 条。这里使用合成日程，真实耗时和主观负担需要由参与者另行测量。
