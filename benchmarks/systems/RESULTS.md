# Do six session implementations preserve the same conversation?

[Design](../panel/EXTENSIONS.md) · [Recorded actions](records/) · [Results](results.json) · [Native workflows](../workflows/RESULTS.md) · [中文](#会话一致性)

**Yes, on all 256 steps of the tested opening.** Each implementation supplied the same
task instruction, public observations and previous actions to a local Qwen 27B model.
We compared every request digest to the Python reference and checked the resulting
actions against both implementations of the service ledger. There was no difference
in requests, actions or scores across the six sessions.

| Session | Changed actions / 256 | Passing months / 16 | Met dates / 64 | Request time (s) | Decision time (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Python | 0 | 4 | 36 | 135.578 | 135.648 |
| OpenClaw | 0 | 4 | 36 | 150.114 | 150.153 |
| LangGraph | 0 | 4 | 36 | 118.012 | 118.063 |
| Pydantic AI | 0 | 4 | 36 | 113.108 | 113.157 |
| OpenAI Agents SDK | 0 | 4 | 36 | 127.268 | 127.314 |
| smolagents | 0 | 4 | 36 | 108.064 | 108.111 |

Each run used **718,424 input and 1,720 output tokens**. The longest prompt
was 4,944 tokens, below the 16,384-token context limit. The model checked
the supplier once in every branch, never contacted the user and made no
invalid or unauthorized attempt. The last deadline passed in six months.
The same four months passed all four deadlines.

Each runner made its own 256 requests. A fresh session began on each of the
16 related branches of one studio opening. Within a run, identical visible
histories produced no conflicting actions. Elapsed time sums local calls and
can include model loading, machine contention and adapter-specific work.
One pass per runtime does not establish a speed ranking.

## Reproduce the comparison

```console
python -m benchmarks.systems.study --verify
python -m benchmarks.systems.study --unpack benchmarks/systems/records/openclaw.json --out runs/session.json
python -m daymark.delegation trace runs/session.json 11 --out runs/branch-11.json
```

The commands use the standard library and reconstruct the encoded conversations,
decisions, budgets and ledger outcomes. See [collection instructions](README.md)
to collect six new sets of replies. The [native workflow experiment](../workflows/RESULTS.md)
changes working memory, candidate menus, policy rules, tool calls and output format.
Its pass counts cannot isolate a framework effect.

## 会话一致性

把任务指令、历史记录、输出格式与模型设置统一以后，五套框架和 Python 参考实现
在同一开局上分别发出 256 次请求。每一步的请求摘要与动作都相同。
每组都完成 4/16 个月，达到 36/64 个截止点。六组共实测 1,536 次调用。
各自的计时包含不同程度的加载和本机竞争，不能据此比较框架速度。

上面三条命令可直接离线复算，并单独导出第 11 号分支。
[各框架自行使用工具和审核规则的实验](../workflows/RESULTS.md)改变了多项条件，
适合比较完整工作流的行为。
