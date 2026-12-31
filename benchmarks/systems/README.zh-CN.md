# 同一项月度委托，换个会话框架会怎样？

[比较六套会话的结果](RESULTS.md#会话一致性) · [原始动作记录](records/)

[English](README.md) · [固定实验方案](../panel/EXTENSIONS.md) · [OpenClaw](openclaw/README.zh-CN.md) · [其他框架](frameworks/README.zh-CN.md)

一项排练室预订衍生出 16 条相关路径。每条路径从空白会话开始，连续执行 16 步。每一步都要带上任务说明、到目前为止的可见观察和此前实际执行的动作。程序核对消息内容和顺序，只接收当前步骤的一次请求，随后转给本机 Ollama。实验没有接入任何真人账户或外部工具。

Python 参考实现与 OpenClaw Agent Core、LangGraph、Pydantic AI、OpenAI Agents SDK 和 smolagents 共用模型与操作约定。可比较会话管理、动作和最终账本。统一的工具边界排除了许多产品差异，结果不适合给完整产品排名。

## 采集和复核

现场运行需要 Python 3.12 独立环境、[锁定依赖](frameworks/requirements.txt)、[指定版本 OpenClaw](openclaw/README.zh-CN.md) 和[方案指定的本地模型](../panel/PLAN.md)。程序会核对权重指纹。每次使用新路径。

```console
python -m benchmarks.systems.study --collect python --sessions runs/months/python --out runs/runtimes/python.json
python -m benchmarks.systems.study --unpack runs/runtimes/python.json --out runs/python-run.json
python -m daymark.delegation verify runs/python-run.json
```

其余运行时分别填入 `openclaw`、`langgraph`、`pydantic_ai`、`openai_agents`、`smolagents`，两个输出路径也分别更换。中断后用原命令加 `--resume`。程序会核对适配器、模型设置、提示和依赖声明，重放已完成的月份，重跑没结束的月份。全部结束后用 `python -m benchmarks.systems.study --summarize --records runs/runtimes --out runs/sessions.json` 合并。

离线复核可重建输入、动作和结果，无法仅凭文件证明采集者身份。请求量和词元数按保留的完整月份统计。内部计时包括模型请求，部分框架还包含调度开销。外层时钟覆盖单次决策方法，包含在该方法中进行的延迟初始化。方法外的准备时间和中断重试均不计入。

## 给自己的智能体保留进度

```console
daymark batch run --agent patient --revision example-1 --world studio --seed 200 --repeats 2 --out runs/batch
daymark batch verify runs/batch
```

可用可信 Python 工厂替换 `patient`，将实际代码、模型和采样配置标为公开版本。随机策略加 `--sampled`。分享计划、每轮记录、用量和索引即可。本机保留会话缓存。缺失的计量留空，不能按零计算。模拟操作可能遭拒，尝试次数与实际服务调用次数应当分开。
