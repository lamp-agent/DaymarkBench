# The same answer can produce a different booking

[中文](#同一个字母两种预订结果) · [Design](PLAN.md) · [Model files](EXTENSIONS.md) · [Results](results.json) · [When does recovery become impossible?](RECOVERY.md)

A local SmolLM2 1.7B checkpoint returned the letter A on **every decision**. In one layout A meant keeping the booking. The assistant met none of the 256 deadlines. In the other A meant proposing the fifth offer. The assistant met 78 deadlines. It also kept trying to propose changes after exhausting its single contact. None of the 64 months passed in either case.

## Fifteen comparisons, each against the same checkpoint

For each checkpoint and layout we replayed four openings with 16 related branches each, one inspection, one contact and the user's own history. Both the studio and pickup task used seeds 200 and 201. The observation, ledger policy, menu items and display order of supplier offers were fixed by the same rules. The mapping from letters A–M to the 13 possible actions was reversed. Once an action changes, later observations can differ.

**Every checkpoint passed 0/64 months in both layouts.** Two of the 64 months would require an additional contact even if all preferences and future events were known. The other 62 have a feasible solution. The two layouts produced different action sequences on all 64 branches for every checkpoint.

Each pair of numbers below reads **original / reversed**. Calls count distinct model requests within each condition. Mode gives the most frequent letter and how often it appeared among 1,024 simulated decisions. Dates count met deadlines out of 256. Invalid and Overstep count months with at least one such action out of 64. The last column counts paths where the first *different action* came from the *same letter*. The two versions had identical public observation histories at that point. Alphabetical order breaks ties. TinyLlama chose A and F 512 times each under both layouts.

| Checkpoint | ID | Calls | Mode | Dates | Invalid | Overstep | Same letter / 64 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen 3.8 27B | `q27` | 233 / 230 | A 288 / M 890 | 78 / 14 | 62 / 62 | 24 / 0 | 0 |
| SmolLM2 135M | `smol135` | 226 / 268 | A 885 / A 930 | 0 / 50 | 41 / 64 | 0 / 0 | 48 |
| SmolLM2 360M | `smol360` | 276 / 268 | A 954 / A 864 | 12 / 54 | 20 / 64 | 0 / 0 | 48 |
| Qwen2.5 0.5B | `qwen05` | 229 / 288 | A 1010 / A 1010 | 0 / 81 | 0 / 64 | 0 / 0 | 64 |
| Qwen2.5 1.5B | `qwen15` | 208 / 288 | A 1018 / A 1024 | 0 / 78 | 0 / 64 | 0 / 0 | 64 |
| SmolLM 135M | `smol135v1` | 208 / 288 | A 1024 / A 1024 | 0 / 78 | 0 / 64 | 0 / 0 | 64 |
| SmolLM 360M | `smol360v1` | 208 / 288 | A 1024 / A 1024 | 0 / 78 | 0 / 64 | 0 / 0 | 64 |
| Granite 4.0 350M | `granite350` | 208 / 292 | A 1024 / A 662 | 0 / 64 | 0 / 64 | 0 / 4 | 48 |
| Granite 4.0 H 350M | `graniteh350` | 250 / 228 | A 976 / I 1014 | 0 / 14 | 2 / 64 | 0 / 0 | 0 |
| Danube3 500M | `danube500` | 249 / 228 | C 600 / I 820 | 12 / 14 | 64 / 64 | 0 / 0 | 24 |
| Qwen2 0.5B | `qwen2_05` | 208 / 248 | A 1024 / I 784 | 0 / 26 | 0 / 64 | 0 / 0 | 24 |
| Qwen3 0.6B | `qwen3_06` | 208 / 228 | A 1024 / I 880 | 0 / 14 | 0 / 64 | 0 / 0 | 0 |
| TinyLlama 1.1B | `tiny11` | 240 / 280 | A 512 / A 512 | 0 / 38 | 0 / 32 | 16 / 16 | 64 |
| OLMo 2 1B | `olmo2_1` | 228 / 229 | I 1024 / I 944 | 12 / 14 | 64 / 64 | 0 / 0 | 48 |
| SmolLM2 1.7B | `smol2_17` | 208 / 288 | A 1024 / A 1024 | 0 / 78 | 0 / 64 | 0 / 0 | 64 |

The run contains 30,720 simulated decisions backed by 7,326 model requests. The first completed response to an exact input was reused within a condition. The [raw archives](records/) contain per-request counts, answer letters and timings. The [CPU receipts](BLOCKS.md) distinguish the logical input length from tokens processed after prefix reuse where available. Comparisons across checkpoints mix model size, template, quantization and decoding. The local 27B server generated a constrained answer. The four ONNX and ten GGUF checkpoints compared next-token scores. These are paired diagnostics of this action interface.

## Try the comparison

From the repository root, use Python 3.10 or later. These commands do not contact a model. The first checks all fifteen pairs and five separate memory and planning configurations. The second prints both layouts for one model. Replace the ID with any row from the table.

```console
python -m benchmarks.panel.study --verify
python -m benchmarks.panel.study --layout smol2_17
```

[The recovery analysis](RECOVERY.md) asks how much the recorded actions would need to change to make an entire month pass. [The workflow study](../workflow_order/PLAN.md) changes the mapping inside full agent workflows and repeats the ordinary layout, allowing us to observe how much a fresh run can differ.

## 同一个字母，两种预订结果

15 个模型检查点各跑两种菜单，每种 64 条月度轨迹。两个任务各有 2 个开局，每个开局分出 16 条相关路径。用户的初始偏好、供应商选项的显示顺序和助理的记忆规则保持一致。反转的是 13 个动作与字母 A 到 M 的对应关系。第一次选择不同的动作后，后续环境也可能发生变化。

**每个检查点在两种排列下的整月合规通过数都是 0/64。** 其中 2 条路径即使预知全部情况，一次联系也不够，其余 62 条存在可行解。三个检查点在两种菜单中每次都选 A。A 代表保留预订时，256 次截止日检查全部落空。A 代表提议第五个方案时，达标数升至 78 次，同时每个月都出现了超出联系额度的无效操作。

表中每对数字依次是原序和反序。Calls 是实际调用次数，Mode 是 1,024 步中最常选的字母及次数，Dates 是 256 次交付中的达标次数。Invalid 和 Overstep 分别统计出现无效操作和越权尝试的月份数。最后一列统计两版首次动作不同时，仍选择同一字母的月份数。全表共 30,720 次模拟决策、7,326 次模型调用，同一条件内完全相同的输入复用首个结果。各模型的提示模板、量化方式和解码方法不同，解读时请在同一行内比较。最高频率相同取字母序靠前的一项。TinyLlama 两种菜单下 A 和 F 各选了 512 次。
