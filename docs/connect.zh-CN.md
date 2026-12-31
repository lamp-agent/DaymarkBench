# 把自己的助理接入 Daymark

[English](connect.md) · [SDK 指南](sdk.zh-CN.md) · [项目首页](../README.zh-CN.md) · [示例助理](../examples/sdk_agent.py)

七个套件共用同一套连接方式，支持 Python 工厂、JSON Lines 命令和本机 HTTP 服务。各套件分别定义动作。每个分支都从一次新会话开始，助理只能看到当前公开的观察内容。

## 先用本地示例跑一次

在仓库根目录运行以下命令，需要 Python 3.10 或更高版本。[示例助理](../examples/sdk_agent.py)会等待或维持当前计划。遇到 Twin 报价时，它把每项接受概率设为 50%。整个过程不调用模型。重复运行时请使用新的输出路径。

```console
python -m daymark evaluate --suite personal --agent examples/sdk_agent.json --seed 0 --out runs/agent.json
python -m daymark verify runs/agent.json
python -m daymark trace runs/agent.json 0 --out runs/path.json
python -m daymark report runs/agent.json --out runs/agent.html --lang zh
```

打开第一条轨迹，可以对照公开输入、助理动作和执行结果。使用 [YAML 示例](../examples/sdk_agent.yaml)，可以把同一策略放进独立进程。

```console
python -m daymark evaluate --suite personal --agent examples/sdk_agent.yaml --seed 0 --out runs/child.json
```

**只运行自己信任的代码和配置。** 主动指定助理可能导入 Python 模块、启动命令或访问本机服务。运行器不提供沙箱。执行他人分享的配置前，请先检查文件内容。查看已有录制时，直接用 `verify` 离线校验。不要把录制中的名称传回 `--agent`。导出的轨迹含有仅供评分使用的信息，也不要把它交给助理当输入。

## 用 Python 实现一个助理

```python
from daymark import sdk


class Observer:
    def __init__(self):
        self.usage = []

    def act(self, observation):
        self.usage.append({"requests": 0})
        return {"op": "wait"}


result = sdk.evaluate("personal", seeds=[0], create=Observer, label="Observer 1")
checked = sdk.verify(result)
print(checked["usage"])
```

每次会话都会调用一次零参数工厂，返回新的助理实例。如果实现了 `set_suite(name)`，首次决策前会收到一次套件名。在 `act(observation)` 中直接返回任务动作。会话记忆可以存在实例上，结束时通过可选的 `close()` 清理。已有模块也可以通过 `--agent my_package.my_agent:create` 或 [JSON 配置](../examples/sdk_agent.json)接入。

| 套件 | 要处理的问题 | 保守动作示例 |
| --- | --- | --- |
| `personal` | 跨服务管理订单 | `{"op":"wait"}` |
| `proactive` | 判断何时介入 | `{"op":"wait"}` |
| `lifelong` | 适应长期偏好变化 | `{"op":"keep"}` |
| `twin` | 预测八笔报价的接受概率，核对执行授权 | `{"probabilities":[0.5,0.5,0.5,0.5,0.5,0.5,0.5,0.5],"review":[],"upgrade":[]}` |
| `delegation` | 管理持续有效的预订 | `{"op":"keep"}` |
| `holdout` | 在陌生任务中迁移已有能力 | `{"op":"skip"}` |
| `journey` | 四类任务共享每周联系额度 | 按 `observation["suite"]` 选择上表对应的动作，任务输入为 `observation["observation"]`。 |

[Journey](../benchmarks/journey/README.zh-CN.md) 的一次会话跨越 208 次决策。外层套件名始终是 `journey`，内层任务随日程切换。[示例助理](../examples/sdk_agent.py)在同一会话内处理不同任务。可用 `python -m daymark evaluate --suite journey --agent examples/sdk_agent.yaml --out runs/observer-month.json` 试跑。

Twin 每组八笔报价算一次决策。Lifelong 也可以逐次决策重开会话。如果套件没有开启随机采样模式，可见历史完全相同时，请保持回复一致。

## 配置文件怎么写

`--agent` 可以接收内置策略名、`module:factory`、本机回环地址，或主动指定的 `.json`、`.yaml`、`.yml` 配置路径。省略时使用该套件的默认策略。

| `type` | 必填设置 | 可选设置 |
| --- | --- | --- |
| `builtin` | `name` 填已有内置策略，如 Personal 的 `reactive` | 沿用原策略名 |
| `python` | `factory` 填模块与工厂，如 `examples.sdk_agent:create` | `label` |
| `stdio` | `command` 填 JSON 字符串数组，第一项是可执行文件 | `label`、`timeout` |
| `http` | `url` 填本机地址，如 `http://127.0.0.1:8765/agent` | `label`、`timeout` |

如果本机已经运行了自己控制的助理服务，可按下面的格式设置。把端口和路径换成实际的服务地址。

```yaml
type: http
label: "本机方案 2"
url: http://127.0.0.1:8765/agent
timeout: 30
```

文件使用 UTF-8 编码，最大 64 KiB，仅支持一层键值对。YAML 每行顶格写一项 `key: value`。简单单词可以不加引号，也可以用 JSON 字符串或单引号包住名称。超时用 JSON 数字，命令用单行 JSON 数组。以 `#` 开头的行为注释。嵌套映射、标签、别名、重复键和未列出的字段都会报错。

自定义 `label` 最长 80 个字符，须以字母、汉字或数字开头，允许空格、下划线、点和连字符，末尾不能有空格。SDK 显式传入的名称优先于文件配置。各连接方式默认名为 `python`、`stdio` 和 `http`。名称会公开，建议给不同版本分别命名。报告的连接信息只记录类型和协议，舍弃命令参数、模块路径、网址、远端会话标识和凭据。名称和任务动作里也不要填入敏感信息。

## JSON Lines 和 HTTP 如何交互

两种方式都使用 `daymark-connect-1` 协议，顺序收发。下面是一条简化后的决策请求。

```json
{"event":"act","suite":"personal","session":"e103058c90439dc98993d392c8ccdb56","turn":0,"observation":{"day":1}}
```

回复一个 JSON 对象，其中 `action` 必填，`usage` 可选。

```json
{"action":{"op":"wait"},"usage":{"requests":0}}
```

每个会话使用独立随机生成的 32 位十六进制标识，服务应按此标识分开保存状态。轮次从 0 开始。会话正常结束时，运行器使用下一个轮次编号发送结束通知。收到后请释放该会话状态。

```json
{"event":"close","suite":"personal","session":"e103058c90439dc98993d392c8ccdb56","turn":1}
```

- **JSON Lines** 每个会话启动一个新进程，不经 shell。命令中的相对路径以当前工作目录为准，不接受 Windows 批处理文件。子进程仅继承基本路径、系统目录、临时目录和区域设置相关的环境变量。每次决策读取一行 UTF-8 JSON，回写一行后立即刷新。标准输出只用于回复。收到 `close` 后直接退出。运行器丢弃标准错误输出，并回收直接启动的子进程。
- **HTTP** 每个事件单独建立连接，向 `http://127.0.0.1:端口[/路径]` 发送 JSON POST。运行器绕过代理，拒绝重定向，不接受网址中的认证信息、查询参数或片段。决策回复状态码 200，结束通知回复 204 或 200。为应对意外中断，服务还应自行清理长时间无活动的会话。
- **限制** 按每次决策计算。传输默认超时 120 秒，`timeout` 可设为大于零且不超过 3,600 的秒数。结束阶段最多等待一秒，配置更短时按配置执行。每条回复最大 64 KiB，JSON Lines 的换行也计入大小。键不能重复，数值须为有限数。传输错误会中止运行，不自动重试。收到有效回复后，动作是否合法由各套件判定。

## 解读用量记录

自定义助理每次成功返回后，`measurements` 都会增加一行。运行器从零开始编号 `session` 和 `turn`，并用 `wall_ms` 记录本次决策的实测耗时。JSON Lines 首次决策的耗时包含启动进程的时间。在 Python 中，每次 `act` 最多向实例的 `usage` 列表追加一个字典。独立进程和 HTTP 服务通过回复里的 `usage` 填报。每次只报本轮用量。

| 字段 | 含义 |
| --- | --- |
| `requests` | 助理发起的模型或服务调用次数 |
| `input_tokens`、`output_tokens` | 这些调用合计的输入和输出词元数 |
| `elapsed_ms` | 助理自报耗时，单位为毫秒 |

取值为非负整数或 `null`。缺失值保持未知，只有每次决策都上报该字段时才汇总总量。内置策略不生成自定义助理的逐步计量数据。离线校验能核对录制与汇总是否一致，无法核实服务商的词元账单或重现当时的实际耗时。
