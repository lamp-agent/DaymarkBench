# Compare the five booking workflows

[简体中文](#如何读懂五套工作流的差异) · [Workflow implementations](README.md) · [Comparison code](results.py)

How often did the model have a choice? When two bookings diverged, did the models select different actions, or did local review change the same selection? This comparison follows one synthetic opening through all 16 combinations of the user's initial preference, the duration of an update, withdrawal of authority and a supplier cancellation.

## Generate and verify

Run from a source checkout with Python 3.10 or newer. Place the five complete workflow records together as `langgraph.json`, `pydantic_ai.json`, `openai_agents.json`, `smolagents.json` and `openclaw.json`. The default directory is `benchmarks/workflows/records`. Use a new output filename.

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

## 如何读懂五套工作流的差异

上面的命令从五份原始记录重新生成比较结果。核验时会再次回放每一步，不调用模型。若要确认框架能否复现中间工具结果，还需按[原生回放说明](README.zh-CN.md)安装对应版本。

先看 `single_option_share`。只有一个候选动作时也会调用模型，所以调用次数相同的工作流，交给模型决定的事情可能差很多。再比较 `model_selected` 和 `submitted`。例如，撤权后模型选了直接预订，审批规则可能把它改为等待或提交申请。只有实际交给模拟器的动作，才会影响越权、联系额度和预订结果。

`pairs` 将同一个分支中只有一方安全完成的情况计入 `flips`。按 `index` 找到对应月份，先看 `first_action` 两侧的候选、选择和审核记录，再对照 `first_deadline_difference`。如果两侧都按时订到了房间，仍可能因为越权而只有一方通过。首次分歧能帮助定位问题，但无法单独证明某个 SDK 更强。五套实现的提示、记忆、菜单和审批规则同时存在差异，16 个分支也共享同一个开局。
