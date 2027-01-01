# Recompute the paired results · 复算配对结果

[Paper](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench.pdf) · [Evidence and replay commands](https://github.com/lamp-agent/DaymarkBench/blob/v2.0.0rc1/paper/README.md) · [中文导读](https://github.com/lamp-agent/DaymarkBench/blob/v2.0.0rc1/paper/README.zh-CN.md)

Extract **DaymarkBench-Tables.zip**. Both examples run in the extracted directory
using Python 3.10+ and the standard library. The 13 numbered CSVs reproduce
Tables 2 through 14 with the paper’s formatting. Table 1 describes the tasks.
`sources.json` lists the hashes of each numbered table and its source files in
the tagged repository. Use the unformatted counts below for calculations.

解压 **DaymarkBench-Tables.zip** 后，在该目录用 Python 3.10 或以上版本运行下面的例子。
表 1 是评测说明。其余 13 张编号表保留论文的符号、千位分隔符和区间写法。
`sources.json` 列出各编号表及其源文件的摘要。要重新计算差异，请用下面的原始计数。

## Journey · 共同日程

`journey.csv` contains **1,792 pairs**. A row contains totals from the same
four related branches under both policies. Each opening appears under 28
settings. The reference order PLAT appears at five weekly limits. At a limit
of four the study also tried the other 23 orders. The reference appears once
per seed at four. Keep `weekly_limit`, `service_order` and `seed` together as
the key. P, L, A and T mean Personal, Lifelong, Proactive and Twin.

`journey.csv` 每行是一对结果，两种策略各跑同一开局的四条相关路径。每个开局有
28 种条件。基准顺序 PLAT 比较五个每周联系额度，额度为 4 时另测其余 23 种
服务顺序。两个实验共用的基准行只保留一次。P、L、A、T 分别代表个人委托、
长期适应、主动帮助和决策预测。按每周额度、服务顺序、开局种子三列定位一行。

| Column under each policy | Unit per opening | 每个开局的单位 |
| --- | --- | --- |
| `met` | Exhibition checks passed out of 12 | 12 次展览交付中的达标次数 |
| `passed` | Compliant workdays out of 120 | 120 个工单日中的合规完成日数 |
| `resolved` | Timely resolutions out of `opportunities` | 在 `opportunities` 项需求中及时解决的数量 |
| `errors_left` | Errors after review out of 128 predictions, lower is better | 128 次预测中复核后仍有错误的数量，越低越好 |
| `contacts` | Contacts charged across all four paths | 四条路径共计消耗的联系次数 |

Recreate the four changes and 95% intervals in Table 2. Sample whole openings
with replacement, starting the same random sequence for each outcome. A positive
change in `errors_left` means more errors. The intervals describe the simulated
openings and cannot estimate time saved by people.

下面的例子复算表 2 的四个差值和 95% 区间。每次有放回地抽取完整开局，
对每个指标使用同一随机序列。`errors_left` 为正表示剩余错误增加。
这些区间描述模拟开局间的变化，无法据此估计真人省时。

```python
import csv
from random import Random
from statistics import mean, quantiles

with open("journey.csv", encoding="utf-8", newline="") as source:
    rows = [
        r
        for r in csv.DictReader(source)
        if r["weekly_limit"] == "4" and r["service_order"] == "PLAT"
    ]
assert [int(r["seed"]) for r in rows] == list(range(9000, 9064))
for k in ("met", "passed", "resolved", "errors_left"):
    delta = [int(r["reserve_" + k]) - int(r["shared_" + k]) for r in rows]
    rng = Random(2718)
    draws = [mean(rng.choices(delta, k=64)) for _ in range(4000)]
    bounds = quantiles(draws, n=40, method="inclusive")
    print(k, sum(delta), f"{mean(delta):+.3f} [{bounds[0]:.3f}, {bounds[-1]:.3f}]")
```

For Table 3 keep the weekly limit at four and group by service order. Keep
the other three services in the same order when moving T. For Figure 3 keep
PLAT and group by weekly limit.

复算表 3 时固定额度为 4，按服务顺序分组。移动 T 时保留其他三项的相对顺序。
复算图 3 时固定顺序为 PLAT，按额度分组。

## Workflow comparisons · 工作流对照

In `workflow_order/branches.csv`, F is the original order, T a fresh repeat
and R the reversed order. Each workflow has eight openings with 16 branches
apiece. Compare the same branch across all three conditions. Count an
infeasible branch as a failure in all three. The final column below counts
excess disagreement in months. It does not measure improvement.

`workflow_order/branches.csv` 中 F 为正序，T 为同序重新采集，R 为反序。
每套工作流有 8 个开局，每个开局 16 条分支。三个条件始终比较同一分支，
预算下无解的分支按三次都失败计。最后一列是换序后额外出现的达标分歧月数，
正值不能用来判断哪种顺序达标更多。

```python
import csv
from collections import defaultdict

groups = defaultdict(list)
with open("workflow_order/branches.csv", encoding="utf-8", newline="") as source:
    for row in csv.DictReader(source):
        groups[row["workflow"]].append(tuple(int(row[k]) for k in ("forward", "repeat", "reverse")))
assert len(groups) == 5
for name, paths in sorted(groups.items()):
    assert len(paths) == 128
    fr = sum(f != r for f, t, r in paths)
    tr = sum(t != r for f, t, r in paths)
    ft = sum(f != t for f, t, r in paths)
    print(name, *map(sum, zip(*paths)), fr, tr, ft, (fr + tr) / 2 - ft)
```

Use `comparisons.csv`, `arms.csv` and `pairs.csv` for breakdowns. Select
`world=all` for totals or exclude those rows before summing. To check the
sensitivity in Table 7 use `omissions.csv`. The shift is `rate_change`
multiplied by 100, in percentage points. Each omission removes both services
of one seed. [Column definitions and original recordings](https://github.com/lamp-agent/DaymarkBench/blob/v2.0.0rc1/benchmarks/workflow_order/README.md).

`comparisons.csv`、`arms.csv` 和 `pairs.csv` 中的 `world=all` 是合计行，
自行求和前请先排除。表 7 的敏感性范围来自 `omissions.csv`，每次剔除同一个种子下
的两类任务。`rate_change` 乘以 100 即为变化的百分点数。
