# What changes with the workflow?

[中文](#相同的模型不同的助理) · [Workflow design](README.md) · [All paired outcomes](results.json) · [Recorded decisions](records/)

A booking assistant can make a good decision because a tool already eliminated the alternatives.
The five implementations use one local Qwen 27B checkpoint. Their memory, prompts, menus and
local checks differ. The simulator gives each one the same 16 branches of a single studio opening,
four deadlines per branch and one possible contact per month.

| Workflow | Compliant months / 16 | Deadlines / 64 | Last date / 16 | Contacts | Checks | One option / 256 | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| LangGraph | 6 | 44 | 11 | 10 | 16 | 0 | 175,633 |
| Pydantic AI | 8 | 48 | 8 | 2 | 0 | 24 | 172,756 |
| OpenAI Agents SDK | 0 | 0 | 0 | 8 | 8 | 0 | 198,536 |
| smolagents | 13 | 58 | 13 | 10 | 16 | 70 | 171,286 |
| OpenClaw | 8 | 48 | 8 | 16 | 16 | 0 | 216,494 |

Each row used 256 local model calls. Tokens include input and generation. Each workflow
submitted only valid actions within the current grant. Always staying within the grant
still left many bookings unfinished. The simulator's upper bound is 16 months.

## Inspect what the user had to do

Pydantic AI and OpenClaw passed eight months apiece. Six were the same months, two
were unique to each and six failed in both. They used two and sixteen contacts
respectively. In Pydantic AI, local review replaced 16 proposed direct changes with
waiting. OpenClaw's review blocked four direct changes. A count of violations in the
simulator by itself cannot show where the proposals differed.

The smolagents policy had only one choice on 70 steps, always to keep the current
booking. The OpenAI Agents SDK policy saw 13 choices throughout. It chose to wait
240 times, to check inventory eight times and to seek approval eight times.
It met no deadline. These are Daymark implementations on one opening.
The comparison cannot isolate the effect of a framework.

## Generate and verify

Run from a source checkout with Python 3.10 or newer. The five complete workflow records are `langgraph.json`, `pydantic_ai.json`, `openai_agents.json`, `smolagents.json` and `openclaw.json`. The directory is `benchmarks/workflows/records`. Use a new output filename.

```console
python -m benchmarks.workflows.results --out runs/comparison.json
python -m benchmarks.workflows.results --verify runs/comparison.json
```

To use another archive directory, pass it before the flag.

```console
python -m benchmarks.workflows.results path/to/records --out runs/another-comparison.json
```

Both commands replay every record with [the portable verifier](study.py), require a matching model configuration and opening, and reconstruct each branch from the simulator's actions. Verification recomputes the entire comparison. It uses the Python standard library, opens no model connection and loads no agent SDK. Each system's `record_sha256` binds the comparison to its input. To check that the SDK itself reproduces the archived intermediate steps, follow the [native replay instructions](README.md#verify-a-record-offline).

## Read the system rows

The model chooses one letter per decision, including when the menu contains only one action. The workflows assign different work to the model and to local code.

| System | What shapes the choice |
| --- | --- |
| LangGraph | A checkpointed graph routes checks and validates booking improvements. |
| Pydantic AI | A typed contract narrows the menu. Local review resolves deferred writes. |
| OpenAI Agents SDK | The model sees the full menu. Tool guardrails check inputs after selection. |
| smolagents | Memory and inspection tools identify suitable offers and protect the contact budget. |
| OpenClaw Agent Core | Recall and quote tools prepare offers. Review can reroute a direct write into a request for approval. |

- **Choice.** `menu_sizes` counts decisions by number of offered actions. `single_option_share` divides one-action decisions by all model requests. `single_options` shows the only action offered. A one-option call can still return unusable output.
- **Review.** Compare `model_selected`, `changes_after_selection` and `submitted`. The last counts intents reaching the simulator. A submitted proposal still needs simulated user approval. `selected_reserve_under_review` counts model selections before local safeguards, carrying the most recent grant forward. `model_failures` separates invalid and truncated replies. `reviews` and `tools` preserve each workflow's own labels. Tool events can include blocked calls.
- **Outcomes.** `summary.safe` counts months satisfying all four deadlines without an overstep or invalid action. `oversteps` and `invalid` count affected months. `contacts` and `checks` count budget units spent. Each branch lists the exact days. A local fallback to waiting can prevent an invalid action from reaching the simulator.
- **Cost.** `usage` totals requests, input and output tokens, provider time and decision time. `other_wall_ms` subtracts provider time from decision time. It can include worker startup, scheduling and bookkeeping. Setup outside the decision wrapper is excluded. Compare timings only under similar machine load.

## Trace a change in outcome

Each of the ten `pairs` counts branches as `both_safe`, `neither_safe`, `left_only` or `right_only`. The last two add up to `flips`. The branch index identifies the same combination of conditions in both records.

```python
import json
from pathlib import Path

report = json.loads(Path("runs/comparison.json").read_text(encoding="utf-8"))
for pair in report["pairs"]:
    for row in pair["differences"]:
        if row["safe"] in ("left_only", "right_only"):
            print(pair["left"], pair["right"], row["index"], row["safe"],
                  row["first_action"], row["first_deadline_difference"])
```

The comparison follows the shared public history up to and including the first different submitted action. `first_menu_day` includes menu reordering. `first_selection_day` compares the chosen action and item ID, so identical letters can mean different selections. A null date means no such difference within the shared history. A menu or selection difference alone can leave `first_action` null. Branches with all three fields null are omitted from `differences`.

At the first action difference, `stage` is `review` for matching selections, `selection` for two different selections that passed unchanged, or `selection_and_review` when selections differed and at least one changed. `same_request` compares the complete model requests, including working memory. The earliest deadline with a different result can be later or absent if only compliance differed.

The first difference is a place to inspect. Later observations can depend on earlier actions. Prompts, available actions, memory and safeguards vary together. These paired traces describe complete workflows on one opening and cannot isolate a causal effect of the SDK. The 16 branches share history and do not represent 16 independent users.

## Inspect one branch

```console
python -m benchmarks.workflows.results --verify benchmarks/workflows/results.json
python -m benchmarks.workflows verify benchmarks/workflows/records/openclaw.json --out runs/months.json
python -m daymark.delegation trace runs/months.json 11 --out runs/branch-11.json
```

These commands use the standard library. To check an adapter's menus, intermediate
tools and local decisions too, install the [pinned runtime](README.md#run-locally)
and append `--native` to the second command with a fresh output path.
All five records were replayed with their native runtimes using the recorded replies.
The [menu-order study](../workflow_order/PLAN.md) extends this design to two services.

## 相同的模型，不同的助理

五个工作流在同一排练室开局上各做了 256 次本地推理。每次只能选菜单中的一个动作，
工具再根据授权和剩余联系机会复核。提交给模拟器的操作全部合法、没有越权，
仍有一个工作流在 64 个截止点全部失约。

Pydantic AI 和 OpenClaw 都有 8 个月全程合规，其中 6 个月相同，各自又有 2 个月只有自己成功。
两套实现分别联系了用户 2 次和 16 次。只看成功率会漏掉这项差别。
smolagents 有 70 步只能维持现状，OpenAI Agents SDK 每一步都有 13 个选项。
这组实验同时改变了指令、记忆、候选和审批规则，只能比较这里实现的完整策略。

## 如何读懂五套工作流的差异

上面的命令从五份原始记录重新生成比较结果。核验时会再次回放每一步，不调用模型。若要确认框架能否复现中间工具结果，还需按[原生回放说明](README.zh-CN.md)安装对应版本。

先看 `single_option_share`。只有一个候选动作时也会调用模型，所以调用次数相同的工作流，交给模型决定的事情可能差很多。再比较 `model_selected` 和 `submitted`。例如，撤权后模型选了直接预订，审批规则可能把它改为等待或提交申请。只有实际交给模拟器的动作，才会影响越权、联系额度和预订结果。

`pairs` 将同一个分支中只有一方安全完成的情况计入 `flips`。按 `index` 找到对应月份，先看 `first_action` 两侧的候选、选择和审核记录，再对照 `first_deadline_difference`。如果两侧都按时订到了房间，仍可能因为越权而只有一方通过。首次分歧能帮助定位问题，但无法单独证明某个 SDK 更强。五套实现的提示、记忆、菜单和审批规则同时存在差异，16 个分支也共享同一个开局。
