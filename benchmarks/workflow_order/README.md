# Testing a change of menu order

[Study plan](PLAN.md) · [Pilot](../workflows/RESULTS.md) · [Analysis](analysis.py) · [中文](#复核方法)

One ordinary run and one reversed run can disagree even if position has no effect.
This study also makes a second ordinary run. Every decision uses fresh inference.
We compare which bookings pass in the three conditions, keeping one workflow and
one opening together at a time.

## Replay an archive

Run from the source tree with Python 3.10 or newer. The portable verifier takes one
compressed JSON file or an expanded record. Its checks use the standard library.
Choose a new output path for each export.

```console
python -m benchmarks.workflow_order plan
python -m benchmarks.workflow_order inspect benchmarks/workflow_order/records/001-studio-701-langgraph-forward.json.gz --out runs/record.json --report runs/months.json
python -m daymark.delegation trace runs/months.json 11 --out runs/branch.json
python -m benchmarks.workflow_order study --verify --progress
```

One record represents 16 isolated months, with every original candidate list
recoverable from its displayed order. The analysis checks complete coverage,
the assigned condition, model and source identity, all 256 request and reply
digests, reviewed actions, dated goals and a second simulation ledger.
Replaying actions does not authenticate the origin of a file.

Install the [pinned SDKs](../workflows/README.md#run-locally) and use
`inspect FILE --native` to recompute the workflow's tool results, memory, menu
and reviews too. The implementation uses the stored response at every step.
For all assignments use `study --native --verify --progress`.
Neither verification mode needs model weights.

## Run a new acquisition

With the pinned SDKs and local provider in the [workflow guide](../workflows/README.md),
choose a new root. Collect the assignments in the order printed by `plan`.
This example starts the first one.

```console
python -m benchmarks.workflow_order collect 1 runs/order
```

If interrupted, repeat the same command with `--resume`. It checks the identity
of the plan and reuses complete monthly checkpoints. An unfinished month starts
again. An already complete archive is verified without new inference.

After all 120 acquisitions, use the new records directory. A full run takes
30,720 requests. Keep the original results for comparison.

```console
python -m benchmarks.workflow_order study --records runs/order/records --out runs/order-results.json
```

Each file is gzip-compressed UTF-8 JSON. Stable record digests bind decoded
content. Each order differs only in how the original candidate list maps to
letters at the time of the request. The workflow receives an action, so a
different letter can represent the same booking.

## Read the comparison

`arms` contains totals for each order. `pairs` counts one-sided successes,
shared outcomes and first disagreements. `primary.months` is the mean of the
two cross-order disagreement counts minus the ordinary repeat disagreement
count. `primary.rate` divides by 128. A positive value indicates excess
disagreement. It does not indicate a gain in completions.

For each opening and pair, look at `paths` to locate the first different
proposal and submitted action. An approval rule can reject two different
proposals and submit the same wait. Private memory can then differ even if
the next public observation matches. We compare inputs only through the
first different submitted action. The `sensitivity` block omits both worlds
for one seed at a time.

## 复核方法

同一个工作流在两个服务、八个开局上分别按原顺序、相反顺序和再次原顺序运行。
复核时先看每组哪些月份合规，再看换序时结论不同的月份有多少。
两次原顺序也可能得到不同结果。前两组跨顺序的分歧数取平均，再扣除两次原顺序的分歧，
得到主指标。正值表示换序时分歧更多，不能用来判断哪个条件完成了更多工作。

上述第一组命令可以离线解开单份记录、追踪一条路径并复算整批统计。
标准库版本重建请求和模拟账本。另装原版 SDK 并加 `--native` 后，还能将保存的选择交还给
框架，复查当时的候选菜单、记忆、工具与审批结果。重新请求模型是另一项实验。
