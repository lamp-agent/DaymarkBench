# 一个月的预订中，助理如何使用工具

[English](README.md) · [五组实测结果](RESULTS.md#相同的模型不同的助理) · [持续委托](../delegation/README.zh-CN.md) · [相同会话对照](../systems/README.zh-CN.md) · [源码与依赖指纹](frozen.json)

日历上的排练室看起来没问题，供应方却可能已悄悄取消。助理若在查库存前就用掉唯一一次联系机会，可能再也无法请用户批准改订。五个工作流分别用不同的记忆、工具和审批机制处理这个问题。

## 五个工作流怎么做

| 命令中的名称 | 月内如何记忆 | 如何处理一次操作 |
| --- | --- | --- |
| [langgraph](langgraph.py) | 图检查点保留长期偏好、临时例外、改订权限和上次库存检查。 | 进入风险时段后转入单独的检查分支。普通分支先用工具报价，改订前再核对一次，拦下没有改善的操作。 |
| [pydantic_ai](pydantic_ai.py) | 根据 Pydantic AI Conversation 中的纠正和例外更新带类型的委托条款。 | 先用工具生成候选。SDK 暂停每个写入请求，等本地审核完成后恢复执行，只有通过审核才提交。 |
| [openai_agents](openai_agents.py) | Agents SDK Runner 从本月独立的内存 SQLite 会话读取用户信号和工具回执。 | 模型可选完整菜单。工具执行前检查授权、硬性要求、重复申请和剩余回复时间。 |
| [smolagents](smolagents.py) | ToolCallingAgent 从 AgentMemory 取回前一次检查和操作的回执。 | 检查报价、选择观察或授权工具，再返回审核后的操作。风险期会为查库存后的申请保留联系额度。 |
| [openclaw](openclaw/README.md) | 每月使用独立的 Agent Core 进程，从 SDK 会话恢复之前的回执和申请。 | 先调用回忆和报价工具。越权的直接改订会被拦下，若用户还有时间回复，可转成同一候选项的审批申请。 |

每步只给工作流一份当前可见观察的副本。最终动作由模拟器执行。即使通过本地审查，提案仍须得到模拟用户批准。模型只返回候选列表中的字母，不能传入代码、工具名、文件路径或新候选编号。无效或被截断的回答会转成等待，推理服务出错会中断采集。

## 离线核验

在源码根目录使用 Python 3.10 及以上版本。可以传入已采集的 `record.json` 或它所在的目录。导出时使用新文件名。

```console
python -m benchmarks.workflows verify runs/graph
python -m benchmarks.workflows verify runs/graph --out runs/months.json
python -m daymark.delegation trace runs/months.json 11 --out runs/branch-11.json
python -m benchmarks.crosscheck runs/months.json --index 11 --trace runs/branch-11.json
```

默认核验只用标准库，检查冻结源码、设置、会话边界、观察、重建后的请求、标准化回答、用量和审核后的动作。核验会重建预订账本，并由第二套实现交叉复核。加上 `--native`，会使用存档中的选择重新运行已安装的工作流，逐步核对记忆、候选列表、工具轨迹、审查结果和最终动作。两种核验都不调用模型。只有原生重演会检查 SDK 能否重新生成记录中的中间结果。

## 在本机运行

四个 Python 工作流使用隔离的 CPython 3.12 环境和[固定版本的依赖](../systems/frameworks/requirements.txt)。OpenClaw 按[独立安装说明](../systems/openclaw/README.zh-CN.md)准备 Node.js 26.15.1 和 OpenClaw 2026.12.20。安装时需要取得依赖包。以下可选测试使用模拟回答。

```powershell
python -m pip install -r benchmarks/systems/frameworks/requirements.txt
$env:DAYMARK_TEST_FRAMEWORKS = '1'
python -m unittest discover -s tests -p 'test_agent_workflows*.py'
```

采集要求本机 Ollama 已在 `127.0.0.1:11434` 运行，并已安装[指定 Qwen 权重](../panel/identity.py)。存档会记录服务版本、权重指纹和生成参数。首次运行请选择新目录。中断后用同一条命令加上 `--resume`，程序会核对已完成的整月记录，并从中断月份的第一天重新开始。

```console
python -m benchmarks.workflows collect langgraph runs/graph
python -m benchmarks.workflows verify runs/graph --native
```

离线核验只需带走 `record.json` 并使用对应版本源码。每步记录工作流上下文、候选、选中字母或失败原因、审核后的操作、工具名、令牌用量和耗时。SHA-256 分别覆盖可见观察、规范化请求和标准化的模型回执。计时包括模型服务耗时和决策函数内部的总耗时，函数外的初始化不计入。指纹可用于发现记录差异，不能证明硬件、计时或服务实际执行的内容。

## 如何解读

所有工作流都用排练室场景 `studio`、种子 200、本人历史、用户纠正和每月一次联系机会。16 个分支共享开局和部分历史。每个分支都使用新会话，各有 16 次决策。每步一次推理，包括仅剩一个候选的步骤，共 256 次。额外的工具调度和检查均在本地按确定规则完成。生成参数固定为温度 0、种子 0、关闭思考、上下文 8,192 个令牌、最多生成 32 个令牌。

这五个工作流由 Daymark 基于不同框架实现。提示词、候选菜单和审查策略同时变化，结果只描述它们在一个合成开局上的完整表现。无法据此单独推断某个框架的作用、给商业成品排名或预测其他领域的表现。
