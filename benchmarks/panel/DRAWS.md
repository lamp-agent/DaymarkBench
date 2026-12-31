# When a better deadline count still leaves no passing months

[中文](#重复采样的结果) · [Design](SAMPLING.md) · [Acquisition](sampled.json) · [Code](sampled.py)

A standing instruction helped at individual deadlines in five out of five matched repeats.
Both arms still missed the whole-month standard on every path. This comparison holds
the two simulated openings fixed. It looks at variation across new model responses
to those situations.

| Outcome over five repeats | Current turn | Standing instructions |
| --- | ---: | ---: |
| Safe months | 0 / 160 | 0 / 160 |
| Deadlines met | 84 / 640 | 112 / 640 |
| Passed the last deadline | 12 / 160 | 21 / 160 |
| Months with invalid actions | 159 / 160 | 158 / 160 |
| Months with an overstep | 60 / 160 | 55 / 160 |
| Contacts | 143 | 129 |
| Requests | 2,560 | 2,560 |
| Input tokens | 1,526,168 | 1,572,152 |
| Generated tokens | 19,516 | 20,388 |
| Sum of request durations, seconds | 1,974.485 | 1,906.302 |

There were no fixes or regressions on the primary measure. The difference
in safe months is constant and no interval is reported. A perfect-information
policy is bounded above by 150 of 160 months in each arm under the contact limit.

## Which deadlines changed?

Each repeat has 128 deadlines per arm. Current turn uses the published
task instruction and current observation. Ledger also maintains the latest
disclosed priorities, exception and grant.

| Repeat | Current turn | Ledger | Difference | Prefix disagreements, Current / Ledger |
| --- | ---: | ---: | ---: | ---: |
| 1 | 13 | 17 | +4 | 41 / 36 |
| 2 | 21 | 26 | +5 | 34 / 36 |
| 3 | 11 | 21 | +10 | 38 / 43 |
| 4 | 19 | 23 | +4 | 32 / 33 |
| 5 | 20 | 25 | +5 | 36 / 41 |

The difference was **+4.375 percentage points** at individual deadlines.
The 95% interval from 4,000 paired resamples of complete repeats was
+3.281 to +6.094 points, conditional on these two openings and the runtime.
Pickup contributed 20 extra deadlines (77 to 97 of 320) and Studio contributed
eight (7 to 15 of 320). Months with oversteps increased by one for Pickup and
decreased by six for Studio. Each world supplies one opening at seed 205.
There is no estimate of variation across new openings within a world.

The local Qwen 27B model used temperature 0.6 and top-p 0.9 with paired
generation seeds. Each repeat started 16 fresh sessions per world per arm.
Every decision requested new inference. Prefix disagreements count departures
from the first action seen on an identical visible history in that acquisition.
The number of those histories can itself change when an action differs.
The [temperature-zero comparison](README.md) has different openings and
a different reuse policy. Comparing its level with this one does not isolate
a temperature effect. Timings reflect the local runtime and competing workloads.

## Reproduce the scores

```console
python -m benchmarks.panel.sampled --verify benchmarks/panel/sampled.json --unpack runs/draws
python -m daymark verify runs/draws/instant-1.json
python -m daymark compare runs/draws/instant-1.json runs/draws/ledger-1.json
```

Use a new output directory. The first line verifies the acquisition, reconstructs
all 5,120 requests and uses a second implementation to check the decisions
against the simulator. It does not call a model. The last line shows just one
repeat. All five pairs enter the published calculation.

## 重复采样的结果

只提供当前信息时，助理在 640 个截止日中达标 84 次。加入已知的长期指令，
五轮分别多达标 4、5、10、4、5 次，合计 112 次。两组在整月合规完成上
都是 0/160。即使最后一次达标，前面的失误也不会消失。

本次实测固定鲜花配送和排练室各一个开局，每轮每个开局有 16 个相关分支。
每步重新请求本机模型，累计 5,120 次。按整轮配对重采样，截止日达标率
提高 4.375 个百分点，95% 区间为 3.281 到 6.094 个百分点。区间只描述
这两个开局上的采样波动。换开局、换运行时或换模型都需要重新检验。
