# OpenClaw Agent Core with simulated booking tools

[简体中文](#模拟预订与审批) · [Install the pinned SDK](../../systems/openclaw/README.md) · [Workflow runner](../study.py) · [Agent Core worker](worker.mjs)

This workflow measures a booking policy built on OpenClaw Agent Core. One restricted Node.js process starts with an empty home for each 16-decision month. Its in-memory message history belongs to the SDK. All bookings, replies and supplier outages come from the Delegation simulator. The worker has no network access, persistent storage, Gateway connection, messaging channel or general-purpose tools.

## Follow a decision

1. The stream adapter requests two local tools. Agent Core runs `recall` against its own messages and `quote` against the current public menu. The record tracks standing and temporary preferences, pending approvals, rejections and permission changes. Quotes cover only feasible offers.
2. The Python runner gives the local model the observation, the tools' findings and a menu of actions. Exactly one model selection enters the workflow. The Node process receives only its menu index. An invalid or truncated selection produces `keep`.
3. Agent Core dispatches the selected tool. Its `beforeToolCall` hook blocks a direct reservation under review. If the same offer can still receive a timely decision within the contact budget, the worker requests a proposal. Otherwise it keeps the existing booking. Read calls and this fallback follow fixed rules and cost no extra model request.
4. The tool receipt becomes part of the SDK's conversation. Only the reviewed intent reaches the simulator. An approval takes effect when the simulator delivers it. A delayed or denied request never grants standing permission.

In an audit, compare `call.proposal` with `action` and `event` on the same step. For example, the tools `recall`, `quote`, `blocked_reserve`, `propose` show a blocked write followed by a request for approval. Check the following observations for the user's answer.

## Run a local check

Follow the [pinned installation instructions](../../systems/openclaw/README.md) and set `DAYMARK_OPENCLAW`. The following tests exercise the actual SDK using scripted choices, with no model service.

```sh
python -m unittest tests.test_workflow_openclaw -v
```

The optional native test runs a simulated month, then starts a new process and replays the stored replies. Verify an existing acquisition with the following command. Native verification compares the tools, memory, model inputs, decisions and outcomes without asking the model again.

```sh
python -m benchmarks.workflows verify runs/openclaw-workflow --native
```

To collect a new run, use the registered local checkpoint and the SDK and Node.js versions pinned in the workflow study. Collection makes 256 local model requests across all 16 branches.

```sh
python -m benchmarks.workflows collect openclaw runs/openclaw-workflow
```

## 模拟预订与审批

每个模拟月启动一个独立进程，OpenClaw Agent Core 在内存中保留 16 步对话。工具只处理模拟预订和公开菜单。进程没有网络、写文件或发送真实消息的权限。

每步先由 SDK 调用 `recall` 和 `quote`，从历史回执恢复偏好、授权和审批状态，再根据公开菜单核算费用并筛选符合约束的选项。模型从候选动作中选一次。当前授权要求审批时，SDK 会拦截直接预订。如果还来得及收到答复且有联系额度，就改为申请本次预订。否则保持现状。审批结果由模拟器在后续步骤送达，单次批准不会恢复长期授权。

按照[安装说明](../../systems/openclaw/README.zh-CN.md)设置 `DAYMARK_OPENCLAW` 后，可以用上面的单元测试命令运行完整的模拟月。回放时逐步比较 `call.proposal`、`event` 和 `action`，可以区分模型最初选了什么、工具拦截了什么，以及最终交给模拟器的动作。原生回放使用已保存的回复，不会再次推理。
