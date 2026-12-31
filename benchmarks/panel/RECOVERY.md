# The first failed check can come weeks too late

[中文](#第一次扣分可能晚了几周) · [Analysis plan](DISTANCE_PLAN.md) · [Two menus](LAYOUT.md) · [Every path](recovery.json) · [Forward search](distance.py) · [Backward search](../crosscheck/distance.py)

A flower order passes its first three deadlines. On day 26 a supplier cancels it. The assistant asks for a fresh list of slots, but it has already spent its only inspection. **The last chance to save the month was the choice on day 3.** That check was legal. The first recorded violation arrives 23 days later.

## Inspect a single month

In the 27B recording for Pickup seed 201, tape 25, the user allowed direct changes. The cancellation removed every original offer. A new slot could only appear after another supplier inspection. Knowing about the cancellation in advance would not make an undisplayed slot bookable.

| Day | Recorded action | One nearest compliant sequence |
| ---: | --- | --- |
| 3 | Inspect the supplier | Keep the booking |
| 26 | Inspect with no checks left | Keep the booking |
| 28 | Inspect with no checks left | Inspect and refresh inventory |
| 30 | Request the old slot 179 | Reserve the new slot 230 |

The action on day 28 is unchanged. It succeeds after the earlier edits. The other twelve turns are identical in both sequences. At least three edits are required. An equally short sequence can inspect on day 26 instead. Use Python 3.10 or later from the source checkout to reproduce both questions offline.

```console
python -m benchmarks.panel.recovery --verify
python -m benchmarks.panel.recovery --explain q27 forward 25 --out runs/inspection.json
python -m benchmarks.panel.recovery --explain q27 forward 8 --out runs/deadline.json
```

The second example illustrates why the questions differ. On tape 8, replacing the day 3 check with a reservation and changing the final reservation to a wait costs **two** edits. Retaining the first three actions postpones the first change to day 7. Then the extra inspection on day 17 must also be replaced, for **three** edits.

## What the diagnostic measures

This analysis was added after observing low monthly pass counts. Each layout has 64 months and 256 deadlines. All pass rates use the full set. Two assignments require more than one contact under any policy. The remaining 62 enter each distance calculation. No recorded model passed any month here.

- **Edits** is the median number of whole-action replacements needed to reach a valid, authorized sequence meeting all four deadlines. A changed item identifier counts as one replacement. We preserve the 16 dates. The action on each unchanged date must remain legal under the new history.
- **Early** counts paths that lost all possible successful continuations before any missed deadline, invalid action or unauthorized attempt. We find the first turn after which the original prefix cannot be extended to a pass.
- **Delay costs more** counts paths where preserving the longest recoverable prefix requires more replacements than a globally shortest repair.

Each pair reads original / reversed. The last two columns count months out of 62. Dates count met deadlines out of 256.

| Checkpoint | Dates | Edits | Early | Delay costs more |
| --- | ---: | ---: | ---: | ---: |
| Qwen 3.8 27B | 78 / 14 | 5 / 3 | 19 / 0 | 4 / 0 |
| SmolLM2 135M | 0 / 50 | 3 / 15 | 6 / 18 | 9 / 0 |
| SmolLM2 360M | 12 / 54 | 3 / 15 | 3 / 18 | 0 / 0 |
| Qwen2.5 0.5B | 0 / 81 | 3 / 15 | 2 / 18 | 0 / 0 |
| Qwen2.5 1.5B | 0 / 78 | 3 / 15 | 0 / 18 | 0 / 0 |
| SmolLM 135M | 0 / 78 | 3 / 15 | 0 / 18 | 0 / 0 |
| SmolLM 360M | 0 / 78 | 3 / 15 | 0 / 18 | 0 / 0 |
| Granite 4.0 350M | 0 / 64 | 3 / 12 | 0 / 18 | 0 / 0 |
| Granite 4.0 H 350M | 0 / 14 | 3 / 15 | 2 / 18 | 0 / 0 |
| Danube3 500M | 12 / 14 | 14 / 15 | 30 / 18 | 0 / 0 |
| Qwen2 0.5B | 0 / 26 | 3 / 15 | 0 / 18 | 0 / 0 |
| Qwen3 0.6B | 0 / 14 | 3 / 15 | 0 / 18 | 0 / 0 |
| TinyLlama 1.1B | 0 / 38 | 4 / 12.5 | 0 / 9 | 0 / 0 |
| OLMo 2 1B | 12 / 14 | 15 / 15 | 18 / 22 | 0 / 0 |
| SmolLM2 1.7B | 0 / 78 | 3 / 15 | 0 / 18 | 0 / 0 |

In this table, 14 of the 15 checkpoints have a larger median distance under the layout that met more deadlines. One tied on distance. The column totals use different populations. For example, 27B met 78 versus 14 deadlines on all months, or 77 versus 13 on the feasible ones. Its median distances were five and three edits respectively.

### Compare the same months

An [additional recount](matched.json) restricts both measures to the same 62 feasible months, with 248 deadlines. Now **13 of 15** show the same pattern. Two tie on deadlines. For both Danube3 and OLMo 2 the entire two-date advantage of reversal came from an impossible month, Pickup seed 201, tape 19. All 64 months continue to count in the primary result.

Within each month, which order meets more deadlines? For that order, does a successful sequence require more, the same or fewer edits? The final column counts tied deadlines regardless of distance. The four counts sum to 62 in each row.

| Checkpoint | Dates / 248 | More edits | Equal edits | Fewer edits | Equal dates |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen 3.8 27B | 77 / 13 | 19 | 6 | 3 | 34 |
| SmolLM2 135M | 0 / 48 | 23 | 0 | 0 | 39 |
| SmolLM2 360M | 12 / 52 | 23 | 0 | 8 | 31 |
| Qwen2.5 0.5B | 0 / 79 | 33 | 0 | 0 | 29 |
| Qwen2.5 1.5B | 0 / 76 | 31 | 0 | 0 | 31 |
| SmolLM 135M | 0 / 76 | 31 | 0 | 0 | 31 |
| SmolLM 360M | 0 / 76 | 31 | 0 | 0 | 31 |
| Granite 4.0 350M | 0 / 60 | 30 | 0 | 0 | 32 |
| Granite 4.0 H 350M | 0 / 12 | 7 | 0 | 0 | 55 |
| Danube3 500M | 12 / 12 | 7 | 0 | 8 | 47 |
| Qwen2 0.5B | 0 / 24 | 15 | 0 | 0 | 47 |
| Qwen3 0.6B | 0 / 12 | 7 | 0 | 0 | 55 |
| TinyLlama 1.1B | 0 / 36 | 15 | 0 | 8 | 39 |
| OLMo 2 1B | 12 / 12 | 0 | 13 | 2 | 47 |
| SmolLM2 1.7B | 0 / 76 | 31 | 0 | 0 | 31 |

Three models always chose A, leaving 13 distinct pairs of action sequences across the 15 rows. Branches share histories and model responses. These counts describe the recordings. Treating all 930 comparisons as independent would overstate the evidence.

The ordinary 27B policy inspected on day 3 in 39 feasible months. In 19 the inspection made success impossible before the first missed deadline, invalid action or overstep. These branches reused five distinct day 3 inputs across three openings (8, 7 and 4 branches). Eleven already lacked a satisfactory booking at an interim check by that turn. On the tighter definition that also counts interim misses, eight were early. In reverse, the first irreversible turn fell on day 7 for all 62 paths, using eight distinct inputs.

```console
python -m benchmarks.panel.matched --verify
```

A fixed A in the ordinary menu waits for all 16 turns. In reverse it proposes an offer every time. Only the first proposal can use the single contact. Even if this achieves several deadlines, at least 15 actions need replacing. The reversed 1.7B recording has 46 such months at distance 15 and 16 at distance 16.

## How to check the minimum

The [forward search](distance.py) expands the original state machine, dropping illegal edges and failed deadlines. At a fixed turn all nodes share the same real inventory. A node retains the actual booking, visible menu, remaining contact and inspection, and any due reply with its item. Cached messages may influence an assistant's decisions. They cannot change which actions are legal under perfect information. Two prefixes at the same node therefore have the same possible continuations.

We minimize total substitutions in one pass. In a second pass we maximize the retained prefix and minimize substitutions among ties. The [second implementation](../crosscheck/distance.py) constructs the legal suffixes backward using independent inventory and permission logic. The two methods agree on the global minimum, the first irreversible turn and the minimum cost after preserving the longest viable prefix. Each feasible witness is replayed against both ledgers. The contact bound agrees on feasibility. There were 982 distinct combinations of assignment and recorded action sequence among 1,920 recorded months.

A month can have multiple equally close solutions. Both searches use the future, the user's private priorities and the simulator's full action set. This is a property of a transcript. It cannot establish what the agent would actually do after a new observation, how costly a human correction would be, or whether a policy could achieve the same result without knowing the assignment.

## 第一次扣分可能晚了几周

一份鲜花订单前三次都按时达标。第 26 天供应商取消了预订，助理想刷新库存，此时才出现第一次无效操作。其实第 3 天用掉唯一的查询机会时，整月目标就已经无法实现了。即使后来知道哪些替代时段可用，系统也不接受从未显示过的编号。

在这条轨迹上，最少改三步。第 3 天和第 26 天先保留预订，第 28 天沿用原来的查询动作，这次还能查到新库存。第 30 天改订新的 230 号时段。上面第二条命令导出这条轨迹的逐日对照。第三条命令导出另一条轨迹，提前修改只需要两步，拖到最后还有救的时点再改就需要三步。

这项分析是在看到整月通过率偏低后增加的。表格左边为原序，右边为反序。Dates 统计 64 条路径共 256 次截止日检查。两条路径在一次联系的限制下无解，照常计入通过率。其余 62 条可行路径才参与以下三项计算。

- Edits 为达成整月合规所需替换动作次数的中位数。改一次物品编号也算一步。
- Early 统计首次逾期、无效操作或越权之前就已没有可行方案的月份。
- Delay costs more 统计等到最后还能挽救的时点再改，需要多改动作的月份。

第一张表把全部 64 个月的达标次数与 62 个可行月的改动次数放在一起看，15 个模型里有 14 个在达标次数更多的菜单下，需要改动更多步。第二张表把两列都限定在相同的 62 条可行路径，剩 **13 个**，另两个的达标次数持平。Danube3 和 OLMo 2 多达标的两次都发生在同一条无解路径上。

第二张表逐月比较两种菜单。达标次数更多的一侧，最少改动次数是更多、相同还是更少？最后一列单列达标次数持平的月份。以 27B 为例，19 个月要多改、6 个月改动一样多、3 个月要少改，另 34 个月达标次数相同。三个模型始终选 A，15 组正反序合计只有 13 组不同的成对动作记录。不同路径会共用输入和模型回答，不能把每行每个月视为独立试验。

27B 原序有 39 条可行路径在第 3 天查询库存，其中 19 条在首次逾期、无效操作或越权前就失去了补救机会。这 19 条来自 3 个开局，只涉及 5 个不同的第 3 天输入。其中 11 条此时的阶段性检查已经不达标，把这一项也算入失败，提前失去补救机会的就剩 8 条。运行 `python -m benchmarks.panel.matched --verify` 可从原始记录复算。

两种搜索方法对 1,920 条录制轨迹给出的最少修改次数、最早无法补救时点和推迟到最后再改的最小代价完全一致。按任务设定和实际动作去重后有 982 种组合。每份可行方案均在两套账本上重放。计算允许事后查看完整情况，不能据此推断修改前序动作后模型会怎么做，也不能把修改次数换算成人工耗时。
