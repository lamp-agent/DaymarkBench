# Does remembering the current instruction keep the whole month on track?

[Fixed comparison](PLAN.md) · [15 checkpoint pairs](LAYOUT.md) · [Recovery by date](RECOVERY.md) · [Repeated draws](SAMPLING.md) · [Decisions](records/) · [Paired estimates](architecture.json)

A booking can be correct today and lapse before the next deadline. A month passes only when all four deadlines are met with no invalid action and no attempt outside the current grant. One message and one supplier check are available for the month.

## A matched test of memory

The two work settings supply eight openings. Each opening branches into 16 months with related histories. For each policy the model makes 2,048 decisions over 128 simulated months. The local Qwen 27B checkpoint, task instructions, choice menu, seeds and feedback rules stay fixed. The policy determines what information accompanies the current observation.

| Information and local checks | Passing months / 128 | Met deadlines / 512 | Months with oversteps | Months with invalid actions | Invalid actions | Contacts | Model calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Current turn | 4 | 144 | 44 | 118 | 168 | 30 | 239 |
| Current turn and standing instructions | 4 | 134 | 36 | 108 | 207 | 32 | 504 |
| Chronological history | 0 | 152 | 46 | 120 | 268 | 36 | 838 |
| Standing instructions and planning aids | 2 | 130 | 52 | 124 | 356 | 48 | 494 |
| Planning aids and permission check | 2 | 130 | 0 | 124 | 366 | 50 | 479 |

**The primary comparison gained two months and lost two.** At every opening, net change in the pass count was zero. Resampling the openings produces a constant result, so the report omits an interval. These observations leave the size of the effect on other openings unresolved.

The memory condition made fewer attempts outside the grant, 102 versus 156. Invalid decisions clustered more heavily. They affected ten fewer months but occurred 39 more times in total. A single count of months with errors would hide the change in frequency.

The permission check vetoed 150 requests across 52 months. It eliminated the targeted oversteps by construction. Both planning policies passed two months. On 44 paths, the first different submitted action was a veto. On 16 paths the selected action already differed at the first divergence. The remaining 68 kept identical actions. The aggregate comparison includes variation in model decisions.

Every exact rendered input was evaluated once within each condition. Repeated prefixes reuse the first completed response. The five arms contain 10,240 simulated decisions and 2,554 model calls. A separate [sampling study](SAMPLING.md) requests a new answer at every turn. Across [five repeats on two fixed openings](DRAWS.md), the ledger met 28 more deadlines out of 640. Neither condition passed a full month.

All eight passes counted across the two primary arms belong to one opening.
Booking once from the original preference, then waiting, passes 32 of these
128 months. See [the opening and negative controls](DIAGNOSTICS.md) for
the drop after cancellation and for disagreements on identical prompts.

## What the letters change

The layout comparison uses a smaller panel of 64 months for each ordering. It reverses the mapping between letters and actions, keeping the underlying supplier offers fixed. Qwen met 78 of 256 deadlines in the original layout and 14 in reverse. Neither layout yielded a passing month. SmolLM-135M-Instruct selected A on all 1,024 decisions in each layout. Its deadline tally went from 0 to 78 solely because A now meant a different action.

The [checkpoint list](checkpoints.json) identifies exact files. ONNX and GGUF runs compare next-token logits for the available letters. The local 27B server produces a constrained choice. Model families, decoding rules, templates and quantization vary. A layout comparison matches a checkpoint to itself.

## Recompute the results offline

Use a source checkout and Python 3.10 or later. Each check reconstructs the prompts and actions, scores the complete ledgers and verifies transitions with a second implementation. Both implementations use the same opening generator.

```console
python -m benchmarks.panel.study --verify-architecture
python -m benchmarks.panel.study --verify
python -m benchmarks.panel.recovery --verify
python -m benchmarks.panel.study --layout q27
python -m benchmarks.panel.study --layout smol135v1
python -m benchmarks.panel replay benchmarks/panel/records/q27-ledger.json --crosscheck --out runs/ledger.json
python -m daymark trace runs/ledger.json 0 --out runs/month.json
```

Use the [CPU execution receipts](BLOCKS.md) where provided. All published timings apply to the recorded acquisition only. They depend on the hardware, runtime, host load and input reuse.

## 中文速读

在[两套菜单](LAYOUT.md#同一个字母两种预订结果)下，15 个模型检查点均未合规完成整月。[逐日复盘](RECOVERY.md#第一次扣分可能晚了几周)展示了一次合法的提前查询如何让 23 天后的供应商取消变得无法补救。

同一款本地 27B 模型，保留当前回合与增加结构化记忆都通过 4/128 个模拟月。后者修复两条路径，也损失两条。每个开局内的净变化都是零，按开局重采样得不到有区分力的区间。两组出现无效操作的月份从 118 降至 108，但无效操作总数从 168 增至 207。两种计数回答不同的问题。

给规划策略加授权检查，能阻止指定的越权动作。对照中这类月份由 52 降至 0，整月通过数仍为 2。判断长期表现，还要看中间的每个截止日。模型在不同运行时下的选项生成方式也不同，版面实验只比较同一检查点的两种排列。
