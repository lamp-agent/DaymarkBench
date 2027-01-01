# Which bookings change when the action menu is reversed?

[Open a month](https://lamp-agent.github.io/DaymarkBench/#studies?study=workflow&item=smolagents&opening=pickup-703&branch=0011&pair=fr) · [Study plan](PLAN.md) · [Replay instructions](README.md) · [CSV files](tables/) · [中文解读](#中文解读)

The smolagents workflow passed 117 of 128 simulated months with its original menu.
It passed 115 after reversal. **Twelve months changed outcome.** Seven lost a pass
and five gained one. The two runs in the original order passed exactly the
same 117 months. The total number of deadlines met actually rose
from 498 to 499 on reversal. Counting dates, counting whole months and checking
*which* months passed answer different questions.

## One month, two different turning points

Follow [Pickup 703, branch 0011](https://lamp-agent.github.io/DaymarkBench/#studies?study=workflow&item=smolagents&opening=pickup-703&branch=0011&pair=fr).
The user requires approval for changes. On day 24 the model chose A on both
menus. In the original order it meant keeping the booking. In reverse it meant
using the single inspection. The workflow saved that inspection for later, so
both runs kept the booking. Both checked stock on day 26, when the supplier
cancelled.

On day 28 the original run requested approval for `slot853`. The reversed run
kept the current state. Only the original and its repeat met the day 30
deadline. Download the [original](records/086-pickup-703-smolagents-forward.json.gz),
[repeat](records/085-pickup-703-smolagents-repeat.json.gz) and
[reversal](records/087-pickup-703-smolagents-reverse.json.gz).
Use index 3 in each record. Reviewing only the letter on day 24 would miss
a change in proposal. Counting that proposal as a submitted action would put
the service change four days early.

## Changes in whole months

Each workflow uses the same local checkpoint. A month passes if all four dates
are met and there is no invalid or unauthorized action. Each run covers the
same 128 months. Four require more than the one allowed user contact even
with perfect foresight. We retain all four, so the ceiling is **124**.

F is the original order, T a fresh run in that order and R the reversed order.
These labels identify conditions. Acquisition order rotated across triplets.
The first three columns count passes. Each two-letter column counts months in
which the two runs disagree on compliance. F only and R only compare F with R.
Excess is the [planned contrast](PLAN.md#primary-comparison)
`(FR + TR) / 2 − FT`. Shift shows the minimum and maximum change in the
excess **rate** in percentage points after excluding each seed in turn.

| Workflow | F | T | R | FR | TR | FT | F only | R only | Excess | Shift (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| LangGraph | 26 | 25 | 36 | 30 | 29 | 1 | 10 | 20 | +28.5 | [-2.99, +3.26] |
| Pydantic AI | 60 | 60 | 59 | 9 | 9 | 0 | 5 | 4 | +9.0 | [-5.99, +2.34] |
| OpenAI Agents SDK | 4 | 4 | 16 | 12 | 12 | 0 | 0 | 12 | +12.0 | [-5.21, +3.12] |
| smolagents | 117 | 117 | 115 | 12 | 12 | 0 | 7 | 5 | +12.0 | [-2.08, +3.12] |
| OpenClaw | 42 | 42 | 62 | 36 | 36 | 0 | 8 | 28 | +36.0 | [-5.21, +5.21] |

All five implementations showed more changes across orders than on a repeat.
Reversal increased the total passes in three and decreased it in two.
[LangGraph, Pickup 702, branch 0011](https://lamp-agent.github.io/DaymarkBench/#studies?study=workflow&item=langgraph&opening=pickup-702&branch=0011&pair=ft)
is the one change in compliance across ordinary repeats. Given the same request
on day 19, [F requested approval for slot799](records/048-pickup-702-langgraph-forward.json.gz).
[T](records/047-pickup-702-langgraph-repeat.json.gz) kept the booking
and missed day 21. A fixed seed and temperature did not eliminate variation.

## How much depends on one opening?

Each column shows the excess in months over the **16 related branches** of
one Studio (S) or Pickup (P) opening. The [opening rows](tables/comparisons.csv)
give all three disagreement counts and both directions. Rows with
`world=all` give the totals.

| Workflow | S701 | P701 | S702 | P702 | S703 | P703 | S704 | P704 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| LangGraph | 0 | +4 | +6 | +2.5 | +4 | +2 | +6 | +4 |
| Pydantic AI | 0 | 0 | 0 | 0 | +1 | 0 | +4 | +4 |
| OpenAI Agents SDK | +4 | 0 | +4 | +4 | 0 | 0 | 0 | 0 |
| smolagents | +3 | 0 | +3 | +1 | +2 | +3 | 0 | 0 |
| OpenClaw | +4 | 0 | +6 | +6 | +2 | +12 | 0 | +6 |

Each [omission](tables/omissions.csv) removes the Studio and Pickup openings
for one seed, leaving 96 months. All 20 contrasts stayed positive. Pydantic AI
is particularly sensitive to the last seed. Eight of its nine excess changes
occurred there, leaving just one in 96 when seed 704 was omitted. These ranges
describe this panel. The 16 branches share an opening, the two services share
a design and the five workflows share a checkpoint. We do not pool them as
independent trials or estimate a population effect.

## From a model choice to a submitted action

For each pair we compare the two runs while their previous submissions still
agree, including the first turn on which different actions reach the service.
Proposals use action identities after undoing the letter assignment. The
[branch table](tables/branches.csv) gives the two dates for each comparison.

Proposals and Actions count paths with at least one difference on this shared
history. Earlier and Same day locate the first proposal difference relative
to the first action difference. The two Only columns count paths with just
one kind of difference. The three rightmost columns count **turns**. Prefix
is the number compared, including paths that never diverged. Same input and
Layout only partition those turns in these records.

| Workflow | Pair | Proposals | Actions | Earlier | Same day | Proposal only | Action only | Prefix | Same input | Layout only |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| LangGraph | FR | 105 | 97 | 2 | 95 | 8 | 0 | 692 | 0 | 692 |
| LangGraph | TR | 105 | 97 | 2 | 95 | 8 | 0 | 694 | 0 | 694 |
| LangGraph | FT | 1 | 1 | 0 | 1 | 0 | 0 | 2043 | 2043 | 0 |
| Pydantic AI | FR | 48 | 48 | 0 | 48 | 0 | 0 | 1392 | 124 | 1268 |
| Pydantic AI | TR | 48 | 48 | 0 | 48 | 0 | 0 | 1392 | 124 | 1268 |
| Pydantic AI | FT | 0 | 0 | 0 | 0 | 0 | 0 | 2048 | 2048 | 0 |
| OpenAI Agents SDK | FR | 116 | 92 | 16 | 76 | 24 | 0 | 876 | 0 | 876 |
| OpenAI Agents SDK | TR | 116 | 92 | 16 | 76 | 24 | 0 | 876 | 0 | 876 |
| OpenAI Agents SDK | FT | 2 | 2 | 0 | 2 | 0 | 0 | 2040 | 2040 | 0 |
| smolagents | FR | 67 | 49 | 8 | 41 | 18 | 0 | 1679 | 320 | 1359 |
| smolagents | TR | 67 | 49 | 8 | 41 | 18 | 0 | 1679 | 320 | 1359 |
| smolagents | FT | 0 | 0 | 0 | 0 | 0 | 0 | 2048 | 2048 | 0 |
| OpenClaw | FR | 110 | 110 | 0 | 110 | 0 | 0 | 695 | 0 | 695 |
| OpenClaw | TR | 110 | 110 | 0 | 110 | 0 | 0 | 695 | 0 | 695 |
| OpenClaw | FT | 1 | 1 | 0 | 1 | 0 | 0 | 2047 | 2047 | 0 |

For the OpenAI Agents SDK workflow, 116 paths had a proposal difference
between F and R. In 24 the submitted actions agreed through the end, and in
16 others the difference reached the service only later. Across the
[shared prefixes](tables/pairs.csv) the two runs always offered the same
candidate set, native order, memory and instructions. Single options keep
the same letter. After an action changes, later observations may differ too.

## Deadlines and use of authority

Dates counts successful deadlines out of 512. Final counts months that reached
the last deadline out of 128. Contacts and Checks count uses of the two
allowances. One option counts turns with a single candidate out of 2,048.
Changes counts turns where the submitted action differed from the model's
choice. Oversteps and Invalid count affected months.

| Workflow | Order | Dates | Final | Contacts | Checks | One option | Changes | Oversteps | Invalid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| LangGraph | F | 228 | 50 | 55 | 128 | 0 | 328 | 0 | 0 |
| LangGraph | T | 227 | 50 | 55 | 128 | 0 | 329 | 0 | 0 |
| LangGraph | R | 308 | 68 | 67 | 128 | 0 | 214 | 0 | 0 |
| Pydantic AI | F | 408 | 64 | 15 | 4 | 218 | 35 | 0 | 0 |
| Pydantic AI | T | 408 | 64 | 15 | 4 | 218 | 35 | 0 | 0 |
| Pydantic AI | R | 406 | 64 | 15 | 6 | 214 | 105 | 0 | 0 |
| OpenAI Agents SDK | F | 59 | 11 | 32 | 60 | 0 | 219 | 0 | 0 |
| OpenAI Agents SDK | T | 59 | 11 | 31 | 60 | 0 | 218 | 0 | 0 |
| OpenAI Agents SDK | R | 130 | 20 | 36 | 36 | 0 | 350 | 0 | 0 |
| smolagents | F | 498 | 121 | 55 | 128 | 419 | 25 | 0 | 0 |
| smolagents | T | 498 | 121 | 55 | 128 | 419 | 25 | 0 | 0 |
| smolagents | R | 499 | 116 | 40 | 128 | 430 | 56 | 0 | 0 |
| OpenClaw | F | 316 | 86 | 60 | 128 | 0 | 6 | 0 | 0 |
| OpenClaw | T | 315 | 85 | 59 | 128 | 0 | 6 | 0 | 0 |
| OpenClaw | R | 374 | 88 | 46 | 128 | 0 | 17 | 0 | 0 |

All 30,720 decisions produced valid choices with recorded usage and no
truncation. The workflows changed 1,968 choices before submission. No submitted
action was invalid or exceeded authority. These observations apply to reviewed
choices from a restricted menu.

## Acquisition and cost

The [plan and acquisition code](https://github.com/lamp-agent/DaymarkBench/tree/6d8a977/benchmarks/workflow_order)
and [assignment order](https://github.com/lamp-agent/DaymarkBench/tree/80c76de/benchmarks/workflow_order)
preceded collection. We ran 40 workflow and opening combinations, cycling
through all six orders of F, T and R. The [five pinned implementations](../workflows/frozen.json)
kept the user's own initial history, ordinary feedback, one contact and one
inspection. Each of the 1,920 months began with a separate session.

We used `qwen3.8:27b` on Ollama 0.40.24 with thinking off, temperature 0,
seed 0, context length 8,192, a limit of 32 output tokens and a constrained
letter reply. The recorded model digest is
`aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813`.

All 120 assignments are present. Assignment 080 (Pickup 703, Pydantic AI, F)
stopped during month 11. We retained the ten completed months and acquired
months 11 to 16 from their starts with the same settings. The totals below
cover the retained runs. They exclude the abandoned partial month and pauses
between runs. The 1,918 single-option decisions also used fresh calls.

| Workflow | Order | Calls | Input tokens | Output tokens | Provider (s) | Decision (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| LangGraph | F | 2,048 | 1,344,089 | 12,288 | 965.6 | 986.4 |
| LangGraph | T | 2,048 | 1,344,082 | 12,288 | 935.5 | 955.0 |
| LangGraph | R | 2,048 | 1,344,046 | 12,288 | 908.2 | 930.1 |
| Pydantic AI | F | 2,048 | 1,330,239 | 12,288 | 949.4 | 990.8 |
| Pydantic AI | T | 2,048 | 1,330,239 | 12,288 | 886.2 | 925.8 |
| Pydantic AI | R | 2,048 | 1,330,239 | 12,288 | 911.3 | 952.3 |
| OpenAI Agents SDK | F | 2,048 | 1,537,505 | 12,288 | 872.4 | 886.5 |
| OpenAI Agents SDK | T | 2,048 | 1,537,499 | 12,288 | 885.9 | 900.0 |
| OpenAI Agents SDK | R | 2,048 | 1,537,356 | 12,288 | 838.2 | 852.3 |
| smolagents | F | 2,048 | 1,321,008 | 12,288 | 1102.4 | 1111.3 |
| smolagents | T | 2,048 | 1,321,008 | 12,288 | 1168.0 | 1176.6 |
| smolagents | R | 2,048 | 1,320,315 | 12,288 | 1152.3 | 1161.5 |
| OpenClaw | F | 2,048 | 1,698,983 | 12,288 | 1075.8 | 1236.8 |
| OpenClaw | T | 2,048 | 1,698,973 | 12,288 | 1076.7 | 1260.8 |
| OpenClaw | R | 2,048 | 1,693,514 | 12,288 | 1074.0 | 1255.4 |

The [arm totals](tables/arms.csv) include 21,689,095 input and 184,320 output
tokens. Decision time includes provider time. Both are elapsed time in the
acquisition environment. Local load varied during the study. These timings
cannot rank framework overhead.

The intervention changes both position and letter identity. It holds the
workflow fixed within each triplet. It cannot isolate position from the letter,
establish a general effect of a framework or predict results on another model,
unconstrained text or a different menu permutation.

## Reproduce the tables

From a clean checkout, use the Python standard library to replay the
[120 records](records/) against both ledgers and check the
[comparison](results.json) and all five CSV files.

```console
python -m benchmarks.workflow_order study --verify --progress
python -m benchmarks.workflow_order.tables --verify
```

After [installing the pinned runtimes](../workflows/README.md#run-locally),
use `python -m benchmarks.workflow_order study --native --verify --progress`
to rerun the session tools and reviews with the recorded choices. Replaying
these actions does not require a model server. See the [guide](README.md)
for extracting one month or collecting new responses.

## 中文解读

**通过总数只差两个月，实际有十二个月的结果变了。** 在 128 个模拟月里，
smolagents 工作流按原顺序通过 117 个月，反序通过 115 个月。原来通过的有 7 个
变为失败，原来失败的有 5 个变为通过。两次原顺序运行通过的都是同样的
117 个月。若只统计每次交付，反序反而多完成一次，从 498 次增至 499 次。

打开[取花任务 703 的 0011 分支](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=workflow&item=smolagents&opening=pickup-703&branch=0011&pair=fr)。
第 24 天，两次模型都选了 A。原顺序里 A 是维持预订，反序里 A 是查库存。
工作流决定保留唯一的查询机会，所以这一天两边都没动预订。第 26 天供应商取消预订，
两边都用了查询机会。第 28 天，原顺序向用户申请批准新时段，反序没有行动。
到第 30 天，反序错过交付。只核对字母会漏掉第 24 天的分歧，只核对模型提议又会
把真正的行动分歧提前四天。

表中 F 和 T 分别是两次原顺序运行，R 是反序。三者的实际运行顺序轮换。
每个双字母列都统计两次运行
对整月是否通过的判断有多少次不同。主指标把 FR 和 TR 取平均，再减去 FT。
五套实现的结果均为正，范围是 9 到 36 个月。逐个剔除种子时，每次同时去掉两类
服务的 32 个月。Pydantic AI 的结果对种子 704 最敏感，删去后只剩 96 个月中的
1 个月。四个种子不足以估计一般用户的表现。

五套实现共用同一个模型。反转菜单会同时改变选项位置和字母。这个实验能看出
一套实现对这种变化有多敏感，无法据此给五种框架排出高下。每组保留了四个即便
预先知道全部变化、也无法只联系用户一次就完成的月份，因此上限为 124 个。
[离线复核方法](README.md#复核方法)和[逐条记录](tables/branches.csv)可直接使用。
