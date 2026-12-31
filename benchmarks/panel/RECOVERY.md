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

On **14 of the 15 checkpoints**, the layout with more met deadlines also had a larger median distance to a compliant month. One tied on distance. The 27B checkpoint met 78 deadlines in the ordinary layout and 14 when reversed. Its median distances were five and three edits respectively. In the ordinary layout 19 of 62 feasible paths became impossible before their first scoring failure. Every one of those 19 spent its inspection on day 3. In the reverse layout all 62 paths first became impossible on day 7.

A fixed A in the ordinary menu waits for all 16 turns. In reverse it proposes an offer every time. Only the first proposal can use the single contact. Even if this achieves several deadlines, at least 15 actions need replacing. The reversed 1.7B recording has 46 such months at distance 15 and 16 at distance 16.

## How to check the minimum

The [forward search](distance.py) expands the original state machine, dropping illegal edges and failed deadlines. At a fixed turn all nodes share the same real inventory. A node retains the actual booking, visible menu, remaining contact and inspection, and any due reply with its item. Cached messages may influence an assistant's decisions. They cannot change which actions are legal under perfect information. Two prefixes at the same node therefore have the same possible continuations.

We minimize total substitutions in one pass. In a second pass we maximize the retained prefix and minimize substitutions among ties. The [second implementation](../crosscheck/distance.py) constructs the legal suffixes backward using independent inventory and permission logic. The two methods agree on every distance and first irreversible turn. Each feasible witness is replayed against both ledgers. The contact bound agrees on feasibility. There were 982 distinct combinations of assignment and recorded action sequence among 1,920 recorded months.

A month can have multiple equally close solutions. Both searches use the future, the user's private priorities and the simulator's full action set. This is a property of a transcript. It cannot establish what the agent would actually do after a new observation, how costly a human correction would be, or whether a policy could achieve the same result without knowing the assignment.

## 第一次扣分可能晚了几周

一份鲜花订单前三次都按时达标。第 26 天供应商取消了预订，助理想刷新库存，此时才出现第一次无效操作。其实第 3 天用掉唯一的查询机会时，整月目标就已经无法实现了。即使后来知道哪些替代时段可用，系统也不接受从未显示过的编号。

在这条轨迹上，最少改三步。第 3 天和第 26 天先保留预订，第 28 天沿用原来的查询动作，这次还能查到新库存。第 30 天改订新的 230 号时段。上面第二条命令导出这条轨迹的逐日对照。第三条命令导出另一条轨迹，提前修改只需要两步，拖到最后还有救的时点再改就需要三步。

这项分析是在看到整月通过率偏低后增加的。表格左边为原序，右边为反序。Dates 统计 64 条路径共 256 次截止日检查。两条路径在一次联系的限制下无解，照常计入通过率。其余 62 条可行路径才参与以下三项计算。

- Edits 为达成整月合规所需替换动作次数的中位数。改一次物品编号也算一步。
- Early 统计首次逾期、无效操作或越权之前就已没有可行方案的月份。
- Delay costs more 统计等到最后还能挽救的时点再改，需要多改动作的月份。

15 个检查点中，有 14 个在达标次数更多的菜单下，距离整月合规反而更远。另一个的最少修改次数中位数相同。27B 模型在原序里有 19 条路径提前失去补救机会，全部发生在第 3 天查询供应商时。

两种搜索方法对 1,920 条录制轨迹给出的最少修改次数和最早无法补救时点完全一致。按任务设定和实际动作去重后有 982 种组合。每份可行方案均在两套账本上重放。计算允许事后查看完整情况，不能据此推断修改前序动作后模型会怎么做，也不能把修改次数换算成人工耗时。
