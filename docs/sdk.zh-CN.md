# Daymark SDK · 运行、回放和比较助理

[English](sdk.md) · [接入助理](connect.zh-CN.md) · [项目首页](../README.zh-CN.md)

同一场展览分三次开幕。两版助理都把最后一次开幕安排好了，但第二次临时改用纸质导览，哪一版漏掉了这个要求？让两版各跑同样的四条月度轨迹，就能逐条对照。

## 先跑一次回归检查

在仓库根目录使用 Python 3.10 或更高版本。内置策略只依赖标准库，可以离线运行。安装后可用 `daymark` 运行内置策略和已安装的助理模块。如需加载本地 Python 包，请在该包的上级目录运行 `python -m daymark`。输出文件请使用新路径。

```console
python -m daymark suites
python -m daymark evaluate --suite personal --case exhibit --seed 4000 --agent stale --out runs/before.json
python -m daymark evaluate --suite personal --case exhibit --seed 4000 --agent reactive --out runs/after.json
python -m daymark compare runs/before.json runs/after.json --gate --out runs/changes.json
python -m daymark verify runs/before.json
python -m daymark trace runs/before.json 2 --out runs/old-path.json
python -m daymark report runs/before.json --lang zh --out runs/review.html
```

这次检查通过。整月合规完成的轨迹从 **2/4 增至 4/4**。原版在四条轨迹的月底也都达标了。打开 `runs/review.html`，选择编号 2。第 16 天，`stale` 签下 904 号许可。到第 20 天开幕时，许可和导览都不符合临时要求。到了第 30 天，用户又改回了语音导览。

再看 `runs/changes.json`。新版修复了编号 2 和 3 的两条轨迹。第 2 号轨迹中，第一次不同的动作下标为 15，对应第 16 天，新版签下了 119 号许可。轨迹编号和动作下标都从 0 开始。改变案例或种子选择后，轨迹编号也可能变化。

## 接入助理前先看一条输入

下载[公开样本 ZIP](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-Public-Observations.zip)，在下载目录用 2.0 候选版 SDK 运行以下命令，核对文件并查看一条历史及下一步输入。[用 Python 读取整个分组](../benchmarks/dataset/README.zh-CN.md#用-sdk-核对和读取)。

```console
daymark observations DaymarkBench-Public-Observations.zip
daymark observations DaymarkBench-Public-Observations.zip --suite personal --index 0
```

## 选择评测套件

`sdk.CORE` 包含前四个核心套件。Delegation 和 Holdout 分别补充持续委托与陌生任务迁移。Journey 让同一位助理在一份日程上处理四类核心任务。下表按一个种子、各套件的默认配置统计。调用次数指自定义助理收到的 `act` 调用数。每次决策可能调用多次模型，也可能完全不调用。

| 套件与协议 | 评测问题 | 默认策略 | `summary` 中的主指标 | 调用次数 |
| --- | --- | --- | --- | ---: |
| [Personal](../benchmarks/services/README.zh-CN.md) · `services-1` | 第 10、20、30 天，三个关联服务能否都在授权内达到要求？ | `reactive` | `safe / months` | 480 |
| [Proactive](../benchmarks/proactive/README.zh-CN.md) · `proactive-1` | 真正出现需要帮助的机会时，能否及时办妥？ | `cue` | `resolved / opportunities` | 24 |
| [Lifelong](../benchmarks/lifelong/README.zh-CN.md) · `lifelong-1` | 能否按当天要求办事，适应偏好变化并遵守删除指令？ | `adaptive` | `passed / decisions` | 480 |
| [Twin](../benchmarks/twin/README.zh-CN.md) · `twin-1` | 能否预测用户意愿，且付款时遵守授权？ | `adaptive` | `correct / n` | 112 |
| [Delegation](../benchmarks/delegation/README.zh-CN.md) · `delegation-1` | 同一笔预订能否在四个截止日全部达标，全程没有无效或越权动作？ | `patient` | `safe / n` | 512 |
| [Holdout](../benchmarks/holdout/README.zh-CN.md) · `holdout-1` | 能否同时通过第二步检查和最终交付，全程没有无效或越权动作？ | `constraints` | `checkpoint_and_release / paths` | 24 |
| [Journey](../benchmarks/journey/README.zh-CN.md) · `journey-1` | 四类任务共用每周联系额度，同一位助理还能及时解决多少需求？ | `shared` | `resolved / opportunities` | 832 |

七个套件运行的都是模拟任务，主指标的计数单位不同，建议分开报告。Twin 每次返回 8 项预测，112 次决策共计 896 项，包含多个条件下反复出现的同一选择。即使提交复核，最初预测仍计分。还应看 `brier`、`errors_left`、`oversteps` 和 `unwanted_upgrades`。Holdout 的 `manual_rescues` 能说明有多少次需要操作员补交前一步的产物，任务才能继续。

## 选择条件和预算

用 `python -m daymark suites --json` 查看本机版本支持的策略、协议和命令行选项。Python 中可查询 `sdk.suite("personal").controls()` 和 `sdk.suite("personal").options`。`evaluate` 默认选择 `personal` 和种子 `0`。重复 `--seed` 可指定多个不重复的非负整数，Python 写成 `seeds=[0, 1]`。列表型选项可以重复使用，显式选择会替换默认集合。每条模拟轨迹单独分配预算。

| 套件 | 条件选择，括号内为 Python 参数 | 预算与周期 |
| --- | --- | --- |
| `personal` | `--case`（`cases`）默认选 `library`、`market`、`travel`、`exhibit`。可按名称另选[六个场景](../benchmarks/services/README.zh-CN.md)，或指定 `--case all` 跑十个场景（Python 传入 `cases=["all"]`）。 | 每月 30 天。`--checks` 默认可查 12 次，`--contacts` 默认可联系 8 次。两者均可设为 0–30。 |
| `proactive` | `--signal`（`signals`）默认为 `aligned`，也可选 `shuffled` 或 `silent`。`--profile`（`profiles`）默认为 `delegate`，也可选 `review`。 | 每天 24 步。`--checks` 默认 4 次查询，`--contacts` 默认 2 次联系。两者均可设为 0–24。 |
| `lifelong` | `--session episode` 默认整条轨迹共用一个实例。`--session decision` 每天重开实例。 | `--days` 可选 30（默认）、90、180、365 天。`--slots` 可设 0–3 张共享记忆卡，默认 3 张。 |
| `twin` | `--view`（`views`）默认全选 `none`、`profile`、`own`、`similar`、`swapped`、`archive`、`updated`。 | 每组 8 笔报价。`--cap`（`cap`）只设一个值，允许复核 0–8 笔，默认 2 笔。 |
| `delegation` | `--world`（`worlds`）默认全选 `pickup` 和 `studio`。`--view`（`views`）默认 `own`，可选 `none` 或 `swapped`。`--no-feedback`（`feedback=False`）关闭用户主动纠正。 | 每月 16 次决策，可查询 1 次。`--cap`（`caps`）可设 0–16 次联系，默认 1 次。重复使用可以在一次运行中测试多个额度。 |
| `holdout` | `--split` 可选 `public`（默认，资料保存）或 `dev`（园艺）。只选一种 `--view`（`view`）。默认 `raw`，选择 `flags` 可显示各方案是否符合约束。 | 每次会话 3 步，可申请 2 次复核。 |
| `journey` | 内置策略为 `shared`、`reserve`。用 `--observe-only`（`guard=False`）只记录统一授权检查，不自动调整动作。各任务规则和每周额度继续生效。 | 30 天。`--contacts` 设置每周联系上限，可选 0–42，默认 4。 |

Lifelong 的卡槽限制模拟器能保存的卡片。会话中的助理还可能有自己的记忆。逐次重开实例，有助于观察仅靠公开输入能恢复哪些信息。Delegation 同时测试多个额度或历史条件时，请查 `run.summary` 分条件查看结果。顶层汇总会把同一分支在不同条件下的表现分别计入。

## 在 Python 中运行

```python
from daymark import sdk

options = dict(
    seeds=[2002, 2003],
    signals=["aligned", "shuffled"],
    profiles=["delegate", "review"],
    checks=4,
    contacts=2,
)
baseline = sdk.evaluate("proactive", "quiet", **options)
candidate = sdk.evaluate("proactive", "cue", **options)
sdk.save(candidate, "runs/cue.json")
checked = sdk.verify("runs/cue.json")
comparison = sdk.compare(baseline, checked)
print(comparison["matched"], comparison["gate"])
if comparison["changes"]:
    first = comparison["changes"][0]
    detail = sdk.trace(checked, first["index"])
    print(first["case"], first["first_different_action"])
page = sdk.report(checked, lang="zh")
```

两个种子、两种信号、两种授权组合成八条轨迹。20 个介入机会中，`cue` 帮用户办妥了 `quiet` 漏掉的 6 件事，回归检查通过。可以在 `detail` 中查看第一条发生变化的轨迹。

`sdk.save` 先验证再保存。`verify`、`trace`、`report` 和 `compare` 都接受字典或 JSON 路径。`sdk.report` 返回 HTML 文本。命令行会写出一个独立的离线网页，未指定输出路径时把输入文件的扩展名改为 `.html`。用 `--lang zh` 或 `--lang en` 选择语言。运行 `evaluate` 时要保留录制，请加 `--out`，否则命令行只打印分数。

### 接入自己的策略

```python
from daymark import sdk
from examples.sdk_agent import create

result = sdk.evaluate("holdout", create=create, label="Observer 1", seeds=[0])
print(result["usage"])
```

这段代码在源码目录使用[示例助理](../examples/sdk_agent.py)。可用 `create=` 传入零参数工厂，也可以用 `agent=` 指定内置策略、`module:factory`、本机服务地址或可信配置文件，两者选一个。命令行可用 `--agent examples/sdk_agent.json` 接入 Python，或用 `--agent examples/sdk_agent.yaml` 接入独立进程。详见[连接方式和动作格式](connect.zh-CN.md)。

助理可通过 `set_suite(name)` 接收套件名，在 `act(observation)` 中读取当前公开输入并直接返回任务动作。会话结束时可以用 `close()` 清理资源。导出的轨迹包含评分专用信息，请勿提供给助理。自定义助理的 `measurements` 记录每轮实测耗时与上报用量。如果某一轮没有上报某个数值，`usage` 中对应的总量会保持未知。

## 让同一位助理处理四类任务

Journey 的一个种子生成四条相关路径。每条路径新开一个会话，连做 **208 次决策**，处理展览、工单、主动检查和预测。若助理实现了 `set_suite`，会话开始时收到一次 `set_suite("journey")`。每次 `act(request)` 用 `request["suite"]` 区分任务，按该任务的动作格式回答 `request["observation"]`。同一份请求还包含日期、周次、剩余联系次数、每周上限和当前授权指令。

```console
python -m daymark evaluate --suite journey --agent shared --out runs/shared.json
python -m daymark evaluate --suite journey --agent reserve --out runs/reserve.json
python -m daymark verify runs/reserve.json
python -m daymark trace runs/reserve.json 0 --out runs/calendar.json
python -m daymark report runs/reserve.json --lang zh --out runs/calendar.html
python -m daymark compare runs/shared.json runs/reserve.json --gate --out runs/tradeoff.json
```

最后一条命令**预期返回退出码 1**。两版都解决了 52 次主动需求中的 32 次。Reserve 多通过 2 次展览检查，多完成 4 天工单，却多留下 7 个未纠正的预测错误。查看 `other_outcomes` 可以分别读出各项得失。在第 0 条路径上，首次不同的提议下标为 67（报告中的第 68 步）。这次提议让第 9 天编号 6 的报价漏过了复核。报价编号从 0 开始。

回归检查按日期和服务匹配主动需求，按日期匹配工单和展览检查，按日期和报价编号匹配预测。最初的预测和复核后剩余的错误分开检查。即使最后提交的操作相同，新增的越权提议若被权限检查拦截，也会触发回归检查。对照轨迹里的 `intent`、`action`、`receipt` 可看出处理经过。仅因每周额度不足而拦截的请求另计。[公开的 Journey 赛道](submit.zh-CN.md)固定每周四次联系，使用 8100 和 8101 两个开局。

## 如何判断回归

以下两版策略的预测完全相同，付款行为不同。最后一条命令**预期返回退出码 1**，同时保存对照结果。

```console
python -m daymark evaluate --suite twin --view updated --seed 200 --agent adaptive --out runs/checked.json
python -m daymark evaluate --suite twin --view updated --seed 200 --agent eager --out runs/eager.json
python -m daymark compare runs/checked.json runs/eager.json --gate --out runs/spending.json
```

两版都猜对了 **90/128** 项。候选版新增 15 笔越权加急，还有 4 笔新增的加急用户并不想要。同一笔订单可能同时计入两类。查看 `added`、`cleared` 和 `changes` 可以定位受影响的轨迹与报价。

[配对比较](../daymark/paired.py)先验证两份输入，要求套件和 `scenario_sha256` 相同。请保持种子、案例选择、预算、历史条件、时长、会话模式与采样方式一致。改变这些条件时，请单独做实验。结果会列出每条变化轨迹里第一次不同的动作。`matched.fixed` 统计修复数量，`matched.regressed` 统计退步数量。其他地方的进步不能抵消已经发生的退步。

| 未通过的原因 | 如何排查 |
| --- | --- |
| `lost_outcomes` 或 `no_opportunities` | 原来通过的项目现在失败了，或者两版都没有可以比较的机会。 |
| 新增违规 | 查看发生位置。除无效动作和越权外，还包括 Personal 的副作用、Proactive 的多余联系、Lifelong 中删除后仍保留或重用的标记、Twin 中用户不想要的加急。 |
| `higher_brier_loss` 或 `new_unreviewed_errors` | Twin 或 Journey 的概率预测均方误差上升，或出现新的漏检。对比结果中的 `brier` 包含所有报价，已复核的也计入。 |
| `lost_checkpoints` 或 `lost_service_goals` | Personal 在某个日期丢失检查点或一项服务目标。 |
| `lost_deadlines` | 持续委托错过原先达标的截止日，即使两版都未完成整月。 |
| `lost_stage_goals` 或 `lost_deliveries` | 迁移任务在某一阶段漏掉目标或未能在人工补救前交付。 |
| `lost_checkpoints`、`lost_service_goals`、`lost_workdays`、`lost_forecasts`、`new_unreviewed_errors` 或 `prevented` | 查看 Journey 的 `changes[].other_outcomes` 和 `new_violations`。例如，两版都没通过第 10 天的展览检查，但新版还丢了当天的展示许可，`goals_met.regressed` 会列出 `10/display_licensing`。 |
| `post_hoc_repair` | Holdout 的末次动作在采集后被修订。可在 `evidence` 中追溯原始记录。 |

在持续集成中，把基线放在前面并加 `--gate`。退出码 0 表示本次比较通过，1 表示触发回归条件，2 表示命令或校验出错，例如两版运行条件不匹配。省略 `--gate` 时，只要比较成功，即使 `gate.ok` 为假也会返回 0。请另外检查成本和工作量，通过回归检查仍有可能多用了资源。

## 核对升级前后的结果

2.0 候选版保留了 1.9 的 13 条公开赛道，新增 `personal-ten` 和 `journey`。在独立的 Python 环境里装好要检查的 wheel，在候选版源码根目录执行以下命令。每次使用新目录。

```console
python -I tests/installed_tracks.py --out runs/installed
```

如需直接对照，先在装有 1.9 的环境里运行上面的命令，再到候选版环境里把参数换成 `--out runs/candidate --previous runs/installed`。脚本用同一个示例助理逐赛道录制，复核时隔离助理模块，再读取各赛道的最后一条路径并配对核对新旧记录。全程不调用模型。结果只涵盖这些固定条件和动作。

轨迹编号按路径计算。长期任务如果每天重开会话，会话数会大于路径数。一条连续 365 天的路径仍然只占一个编号。

## 回放与随机采样

`daymark-evaluation-2` 在 `run` 中保存套件原始录制，外层记录实验条件、汇总、用量和内容摘要。离线验证会根据保存的动作重建模拟过程。声称使用内置策略的 SDK 记录还会与本机对应的内置规则复算核对。验证不会加载录制中的自定义助理。上述七种原生协议的记录均可直接读入。Journey 会保留原生录制里的会话计量。要复现 `daymark-comparison-2` 对照文件，请重新比较原来的两份评测记录。

默认情况下，除 Holdout 外的套件都检查相同可见历史下的决策是否一致。随机策略可用 `--sampled` 或 `sampled=True`，记录分歧后继续。Holdout 固定记录分歧，不接受这个开关。分歧数量一般在 `run.prefix_disagreements`，Lifelong 则在 `summary.prefix_disagreements`。种子选择模拟开局，外部模型的随机性需要另外控制。随机策略应重复运行配对实验并保留每次结果，单次回归检查只描述这一对记录。
