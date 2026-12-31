# What does a passing month tell us?

[中文](#一个月通过了能说明什么) · [Model panel](README.md) · [Results](diagnostics.json) · [Code](diagnostics.py)

**Both Current turn and Ledger passed 4 of 128 months. All their passes came
from the same opening, pickup 203.** A policy that makes a single booking
from the initial preference and then waits passed 32 months. Which months
pass matters when assessing whether an assistant can handle later changes.

This is a **post hoc** analysis of existing public decisions and seven simple
controls. The two settings and seeds 200–203 give eight openings. Each
opening generates 16 related paths by varying initial preference, duration
of an update, withdrawal and cancellation. There are 64 preference pairs.
Both paths in a pair must pass, with all other factors held fixed. There are
also 64 paths with a cancellation. All paths stay in the denominator. Even
with hindsight, at most 124 of 128 can pass under the one-contact limit.

## Recompute offline

From a source checkout with Python 3.10 or later, run either command below.
The second requires a new output path.

```console
python -m benchmarks.panel.diagnostics --verify
python -m benchmarks.panel.diagnostics --out runs/panel-diagnostics.json
```

The script verifies the [five archived conditions](architecture.json), uses
the forward Ledger acquisition from the layout study as a repeat on a subset,
and runs the seven controls. The [second scorer](../crosscheck/README.md)
checks transitions and scores using the same opening generator. No new
inference is needed.

## Where the five conditions failed

Each condition has 2,048 decisions. A month passes only if all four deadlines
are met and there is no invalid action or unauthorized attempt. Every invalid
action in these records was an extra supplier check or a proposal after the
one contact had been used. All model choices decoded to a menu letter.

| Condition | Passing opening | Passes / 128 | Pairs / 64 | Passes with cancellation / 64 | Extra checks | Extra proposals | Months with invalid actions |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Current turn | pickup 203 | 4 | 0 | 0 | 154 | 14 | 118 |
| Ledger | pickup 203 | 4 | 0 | 2 | 184 | 23 | 108 |
| History | None | 0 | 0 | 0 | 266 | 2 | 120 |
| Planner | studio 200 | 2 | 0 | 0 | 270 | 86 | 124 |
| Guard | studio 200 | 2 | 0 | 0 | 278 | 88 | 124 |

The menu retains unavailable actions. A valid letter can still exceed a
budget. Ledger had fewer months with invalid actions than Current turn,
but more invalid actions in total, 207 versus 168. The supplier check ran
at the designated risk tick in 10 Ledger months and 4 Current turn months.
A check at that tick can reveal a cancellation on the next turn.

## How far can a simple rule get?

Each position control reserves one displayed offer on day 1 and waits for
the rest of the month. All five positions are shown. The last two controls
use the public eligibility and cost functions. One books the best eligible
offer for the disclosed initial preference. The other also books on day 8
using the new priority, ignoring whether it expires. Neither keeps memory.

| Rule | Passes / 128 | Met deadlines / 512 | Pairs / 64 | Passes with cancellation / 64 |
| --- | ---: | ---: | ---: | ---: |
| Offer 1 | 8 | 104 | 0 | 0 |
| Offer 2 | 12 | 134 | 0 | 0 |
| Offer 3 | 4 | 62 | 0 | 0 |
| Offer 4 | 0 | 0 | 0 | 0 |
| Offer 5 | 8 | 116 | 0 | 0 |
| Initial preference | 32 | 312 | 0 | 0 |
| Initial preference and update | 48 | 376 | 16 | 0 |

Direct booking is allowed on both dates. The controls make no checks or
contacts and incur no invalid actions or oversteps. They can pass when a
booking remains suitable, yet every cancellation defeats them. These rules
use structured inputs directly. Their results show how much the task can
reward early choices. They do not measure the contribution of memory in
a language model.

## Repeated prompts across acquisitions

| Left vs right | Openings | Months | Distinct prompts left / right | Same prompts | Different choices on those prompts | Months with different submitted actions | Deadlines met left / right |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Planner vs Guard | 8 | 128 | 494 / 479 | 474 | 6 | 60 | 130 / 130 |
| Ledger vs layout Ledger, forward | 4 | 64 | 235 / 233 | 186 | 14 | 50 | 82 / 78 |

The second comparison uses seeds 200 and 201 only. Both acquisitions used
the forward mapping and passed zero of these 64 months. In the first
comparison 44 of the 60 first action differences came from a veto of the
same choice. In the other 16 the selected letters already differed.

The verifier reconstructs the exact system and user strings with the
[frozen renderer](decisions.py). It matches their joint SHA-256 across
acquisitions. The archive lookup keys also include an experiment label
that never reaches the model. The [backend](backends.py) adds the same
JSON instruction and A–M schema to every request. All six records agree
on checkpoint digest, Ollama 0.40.24, disabled thinking, temperature 0,
seed 0, context 4,096 and output cap 32. Recorded input token counts agree
on every matched prompt.

Each exact prompt was evaluated once per acquisition. A repeated prefix
can affect many paths. Matching prompts anywhere in two runs counts each
distinct prompt once, even after histories have diverged. First action
differences compare only the common history. These frequencies describe
recorded choices conditional on prompt overlap. They cannot identify the
source of variation or estimate a general repeatability rate.

## 一个月通过了，能说明什么？

这是对公开记录的**事后分析**。上面的命令可以离线核对原来的五组
模型决策、一次同条件重复采集和七组简单规则，无需调用模型。

两种场景各取四个种子，合计八个开局。每个开局有 16 条相关路径，
分别改变初始偏好、更新的持续时间、授权撤回和供应商取消。128 个
模拟月都纳入统计。即使预知未来，受每月一次联系额度限制，最多也
只有 124 个月可以通过。其余条件固定、只改变初始偏好的两条路径
均通过，才算一对成功。五组模型都是 0/64 对。

只看当前回合和使用结构化记忆都通过 4/128 个月，成功全部集中在
pickup 203。前者有 118 个月出现无效操作，后者为 108 个月，但无效
操作总数从 168 增至 207。五组的返回字母都能解析。无效操作来自
供应商查询额度用完后再次查询，或联系额度用完后再次提案。

首日固定预订菜单第 1 至 5 项，此后一直等待，分别通过 8、12、4、0、
8 个月。首日按公开约束和初始偏好选最优项，通过 32 个月。再在第 8 天
按更新后的偏好重选一次，忽略更新何时失效，通过 48 个月、16 对偏好。
七条规则都没有在供应商取消的 64 条路径上通过。简单规则直接使用
结构化数据。这组对照说明只凭较早的选择就有机会通过整月，不能用来
估算模型记忆的作用。

两次结构化记忆采集只比较共同的四个开局。逐字相同的 186 个提示词里，
14 个返回不同选项，64 条路径里有 50 条出现动作差异。规划组和加授权
检查组的 474 个相同提示词里有 6 个选择不同。两组有 60 条路径出现
动作差异，首次分歧中 44 条是相同选择被拦截，16 条在选择时就不同。

核验时重新生成系统和用户消息，按两段文本共同计算的指纹匹配，并检查
后端代码、模型摘要、服务器版本和生成参数。同一提示词在每次采集内
只请求一次，重复使用会影响多条路径。这里的频率仅描述两次采集中都
出现的提示词，无法据此确定波动原因或推断其他请求的重复性。
