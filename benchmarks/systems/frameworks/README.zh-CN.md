# 用四种智能体框架运行持续委托评测

[English](README.md) · [评测规则](../../delegation/README.zh-CN.md) · [本机模型接入示例](../../../examples/delegation_local.py)

每个框架负责保存一个模拟月的对话。任务说明、可见观察和此前的标准化动作保持一致，四者都向同一本机服务请求决策。后端完全确定时，四组动作应当一致。这项对照检验框架能否正确传递历史、执行协议，无法据此给框架的综合能力排名。

| 模块 | 如何保存一个月的会话 |
| --- | --- |
| [langgraph](langgraph.py) | LangGraph 的决策节点从独立内存线程恢复[对话检查点](https://docs.langchain.com/oss/python/langgraph/add-memory)。 |
| [pydantic_ai](pydantic_ai.py) | Pydantic AI Agent 调用 [FunctionModel](https://ai.pydantic.dev/models/function/)，每次把返回的 [Conversation](https://ai.pydantic.dev/message-history/) 交给下一次运行。 |
| [openai_agents](openai_agents.py) | Agents SDK Runner 逐步读写独立的 [SQLite 内存会话](https://openai.github.io/openai-agents-python/sessions/)，由自定义模型连接本机服务并[关闭运行追踪](https://openai.github.io/openai-agents-python/tracing/)。 |
| [smolagents](smolagents.py) | [ToolCallingAgent](https://huggingface.co/docs/smolagents/reference/agents) 保留任务和动作步骤。适配器只把规范化后的动作交给固定的 `final_answer` 工具，模型不能指定要执行的工具。 |

## 从源码运行

在独立的 CPython 3.12 环境中，从仓库根目录安装可选依赖。[requirements.in](requirements.in) 固定直接使用的接口版本，[requirements.txt](requirements.txt) 还包括间接依赖。

```console
python -m pip install -r benchmarks/systems/frameworks/requirements.txt
```

以下 PowerShell 示例假设模型在本机 8080 端口提供服务。请换成实际端口和模型名。只接受明确指定的本机回环地址与端口，不加路径。请求不携带密钥，不经过代理，不跟随重定向，也不会重试或切换到云端。

```powershell
$env:DAYMARK_BASE_URL = 'http://127.0.0.1:8080'
$env:DAYMARK_MODEL = 'local-model'
python -m daymark.delegation run --agent benchmarks.systems.frameworks.langgraph:create --view none --sampled --out runs/langgraph.json
python -m daymark.delegation verify runs/langgraph.json
```

更换框架时，替换命令和输出路径里的 `langgraph`。默认每次运行有 16 个独立月份，每月 16 步，共发出 256 次请求。服务需支持非流式 `POST /v1/chat/completions`，温度为 0，`response_format={"type":"json_object"}`。在 `choices[0].message.content` 中返回单条动作的 JSON 字符串。格式有误记为无效动作，连接或 HTTP 出错则停止运行。

适配器只保留前文摘要，每次发出请求前都检查框架传回的历史。Python 实例的 `usage` 列表按步记录请求数、服务提供的输入输出词元数以及耗时毫秒数。标准运行文件保存可重放的动作，验分时无需框架或模型服务。

## 无需模型的可选测试

```powershell
$env:DAYMARK_TEST_FRAMEWORKS = '1'
python -m unittest discover -s tests -p 'test_daymark_frameworks*.py' -v
```

测试会在本机临时端口按脚本返回动作，逐次比对四种框架的 1,024 份请求和本机模型接入示例，检查交错运行的独立会话及异常处理，最后关闭服务并离线复核记录。未设置测试开关时，常规测试不加载第三方框架。
