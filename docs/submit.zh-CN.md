# 提交公开赛道结果

[English](submit.md) · [SDK 指南](sdk.zh-CN.md) · [接入助理](connect.zh-CN.md) · [提交目录](../submissions/README.md)

每条公开结果是一个 `daymark-submission-1` JSON 文件，包含完整的 SDK 评测录制、逐步用量、系统声明和内容摘要。复核者仅凭文件就能重建任务结果，无需安装或执行提交者的助理。

**所有提交命令均在本机运行，不会自动上传。** 复核收到的文件时，直接用 `submit verify`。只有在明确要运行自己信任的代码或服务时才使用 `submit run`。

## 在本机生成第一份结果

在仓库根目录使用 Python 3.10 或更高版本。输出文件请选新路径。[仓库里的示例助理](../examples/sdk_agent.py)会维持当前预订，不调用模型。`studio` 赛道有 16 次会话，每次决策 16 步。

```console
python -m daymark submit tracks
python -m daymark submit run --track studio --agent examples.sdk_agent:create --label Observer --team Example --revision demo1 --model "No model" --runtime Python --architecture rules --out runs/observer-entry.json
python -m daymark submit verify runs/observer-entry.json --unpack runs/observer.json
python -m daymark report runs/observer.json --lang zh --out runs/observer.html
python -m daymark trace runs/observer.json 0 --out runs/observer-path.json
```

`submit verify` 离线回放保存的动作。加上 `--unpack`，会把验证过的 `daymark-evaluation-2` 录制写入新文件，供常规 SDK 命令使用。打开 `runs/observer.html` 查看全部轨迹，或在 `runs/observer-path.json` 中查看第一条。复盘文件留在 `runs/` 目录。收到别人的结果时，把 `submit verify` 后的输入换成那份 JSON 的路径即可。不要把收到的文件传给 `--agent`。

### 在同一赛道比较

这里用本机的 `patient` 内置策略作对照。下面的命令与 `studio` 采用相同的场景、种子、历史条件、联系额度和反馈设置。

```console
python -m daymark evaluate --suite delegation --world studio --seed 200 --view own --cap 1 --agent patient --out runs/reference.json
python -m daymark compare runs/reference.json runs/observer.json --out runs/comparison.json
```

内置策略安全完成了 16/16 个月度任务，示例助理完成了 0 个。示例提交能通过验证，因为保存的动作确实能重现这个结果。内置策略可以作为参考。公开提交则需要通过 Python、JSON Lines 或本机 HTTP 连接层逐次计量。

比较两份外部提交时，分别用 `submit verify --unpack` 导出到两个不同的文件。先核对 `track`、`evaluation.sampled` 和 `evaluation.scenario_sha256` 一致，再用 `daymark compare` 比较两份导出的评测录制。基线在前，分别检查修复、退步、新增违规和用量。需要在出现[回归](sdk.zh-CN.md)时返回失败状态，可以加 `--gate`。即使两条赛道来自同一个套件，也应分开比较。

## 选择 15 条固定赛道之一

`python -m daymark submit tracks` 会列出各项完整设置。Python 中的 `submission.settings(track)` 返回可直接传给 `sdk.evaluate` 的关键字参数。下表的种子范围含两端，调用次数为 `act` 的总调用数。一次决策可能完全不调用模型，也可能多次调用。

| 赛道 | 套件 | 种子 | 固定条件 | 调用次数 |
| --- | --- | --- | --- | ---: |
| `personal` | Personal | 4000–4001 | 4 个案例，每月 12 次查询、8 次联系 | 960 |
| `personal-limited` | Personal | 4000–4001 | 同样的案例，每月 4 次查询、4 次联系 | 960 |
| `personal-ten` | Personal | 4010–4011 | 10 个案例，每月 12 次查询、8 次联系 | 2,400 |
| `proactive` | Proactive | 2000–2007 | 3 种信号 × 2 种授权，4 次查询、2 次联系 | 1,152 |
| `proactive-limited` | Proactive | 2000–2007 | 同样的 6 种组合，2 次查询、1 次联系 | 1,152 |
| `lifelong` | Lifelong | 300 | 90 天，3 张记忆卡 | 1,440 |
| `lifelong-limited` | Lifelong | 300 | 90 天，1 张记忆卡 | 1,440 |
| `lifelong-year` | Lifelong | 300 | 365 天，3 张记忆卡 | 5,840 |
| `twin` | Twin | 200–203 | 7 种历史条件，每组 8 笔报价可复核 2 笔 | 448 |
| `twin-unassisted` | Twin | 200–203 | 同样的历史条件，无复核额度 | 448 |
| `delegation` | Delegation | 200–203 | 取件与工作室，本人历史，1 次联系，启用反馈 | 2,048 |
| `studio` | Delegation | 200 | 只测工作室，本人历史，1 次联系，启用反馈 | 256 |
| `transfer` | Holdout | 300–309 | 公开任务，原始方案 | 240 |
| `transfer-flags` | Holdout | 300–309 | 公开任务，显示各方案是否满足约束 | 240 |
| `journey` | Journey | 8100–8101 | 四类任务每周共用 4 次联系额度，开启授权检查 | 1,664 |

Lifelong 每次决策都重开实例。Twin 每次调用评估 8 项预测。除 `transfer` 和 `transfer-flags` 外，随机策略都可以在 `submit run` 时加入 `--sampled`。两条迁移赛道固定记录相同输入下的行动分歧，不接受该开关。只与采用相同采样模式的记录比较，并重复运行。

### 选择十个独立案例或一张共享日历

**Personal Ten** 包含 `library`、`market`、`travel`、`exhibit`、`campus`、`roster`、`energy`、`newsletter`、`pantry` 和 `expenses`。每个案例和种子的组合都运行四段独立会话，每段 30 天。得分统计 80 个模拟月中有多少个月安全完成任务。三个检查点都通过，且全月没有无效或越权动作，才算通过该月。原有两条 Personal 赛道仍沿用前四个案例和原来的种子。

**Journey** 在一张 30 天日历内使用同一个助理实例，连续做 208 次决策。每轮读取 `suite` 和 `observation`。Personal、Lifelong、Proactive 和 Twin 共用每周的联系额度。动作送达服务前先检查授权，录制同时保留助理原意和实际执行的动作。排名按八张日历中 92 个主动帮助机会里解决的需求数计算。同时查看 24 个布展检查点的达标数、240 个工单的通过数、256 项预测的正确数、复核后剩余的预测错误以及受预算限制而被拦截的动作数。例如，预留联系额度可能多解决一些需求，也可能让更多预测得不到复核。

任选下面一组命令，即可用[示例助理](../examples/sdk_agent.py)在本机检查完整交接流程。

```console
python -m daymark submit run --track personal-ten --agent examples.sdk_agent:create --label Observer --team Example --revision demo1 --model "No model" --runtime Python --architecture rules --out runs/personal-ten-entry.json
python -m daymark submit verify runs/personal-ten-entry.json --unpack runs/personal-ten.json
python -m daymark submit run --track journey --agent examples.sdk_agent:create --label Observer --team Example --revision demo1 --model "No model" --runtime Python --architecture rules --out runs/journey-entry.json
python -m daymark submit verify runs/journey-entry.json --unpack runs/journey.json
```

## 打包自己的结果

将示例中的助理和公开名称换成自己的。可使用 `--agent module:factory` 或可信的 [JSON、YAML 配置](connect.zh-CN.md)。助理根据公开输入返回任务动作，需要跑完整条赛道。已有设置完全匹配的 SDK 录制时，`pack` 可以直接验证并打包，无须再次调用助理。下面用刚才导出的示例录制演示。

```console
python -m daymark submit pack runs/observer.json --track studio --team Example --revision demo1 --model "No model" --runtime Python --architecture rules --out runs/repacked.json
python -m daymark submit verify runs/repacked.json
```

两次打包得到的内容摘要相同。重新运行助理则可能不同，因为录制包含实际耗时。只跑部分案例、缺少逐步计量的原生记录，或采集完成后再修改末次动作的 Holdout 结果，都不能作为新提交打包。

| 字段 | 填写内容 |
| --- | --- |
| `--label` | `run` 使用的公开助理名。`pack` 沿用原 SDK 录制中的名称。 |
| `--team`、`--revision` | 公开团队名和参评系统版本 |
| `--model`、`--runtime` | 可公开的模型名称与运行环境。示例规则策略填 `No model` 和 `Python`。 |
| `--architecture` | 从 `rules`、`direct`、`memory`、`planner`、`guarded`、`workflow`、`hybrid` 中选一项 |
| `--parameters-m` | 模型参数量，单位为百万，填 1 至 1,000,000,000 的整数。例如 70 亿参数填 `7000`。未知或不适用时省略。 |

公开名称最长 80 个字符，以字母、汉字或数字开头。可用字母、汉字、数字、空格、点、下划线和连字符。按每次决策上报调用次数、词元数和耗时毫秒数，填写不超过 `2^53 − 1` 的非负整数。缺失值保留为 `null`。

**团队身份、架构、模型规模、运行环境和成本均由提交者自报。** 离线验证可以核对计数与回放结果，无法证明提交者身份、实际账单或生成动作的模型。

## 准备只含数据的 PR

分享之前，请检查整个 JSON。运行前就应处理好隐私，避免凭据、个人标识、内部备注、本机路径、服务地址和未公开文本进入公开名称或动作。如果录制已含私人内容，请保留在本机，清理源头后重新生成。

每条结果在 `submissions/` 下放一个普通 UTF-8 JSON 文件，最大 16 MiB。文件名严格使用验证结果顶层的 `entry["sha256"] + ".json"`。这个摘要根据结构化内容计算，直接对文件字节求摘要可能得到不同的值。本机验证也可使用 `observer-entry.json` 这样的工作文件名。

检查完自己的结果后，替换下面代码中的输入路径，再从仓库根目录运行。它会按正确文件名创建新文件，不覆盖已有条目。教程示例只在本机练习即可。

```python
import json
from pathlib import Path
from daymark import submission

entry = submission.verify("runs/observer-entry.json")
target = Path("submissions") / (entry["sha256"] + ".json")
with target.open("x", encoding="utf-8", newline="\n") as out:
    json.dump(entry, out, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    out.write("\n")
print(target)
```

决定公开时，再单独发起 PR。变更中只包含按上述规则命名的 JSON。不要附带代码、权重、配置、日志、网页、解包后的评测录制或单独导出的轨迹。以上代码不会暂存、提交或上传文件。

## 公开复核能证明什么

新增结果时，PR 只添加 `submissions/<sha256>.json`。仓库使用合并前的评测器检查候选数据。相同评测摘要无法重复提交。同一赛道、采样模式、团队、助理、版本的组合也只能提交一次，名称比较前使用 Unicode NFKC 规范化，忽略大小写和重复空格。更新系统后请标明新版本。检查通过后仍需维护者审核合并。

复核者只需要可信版本的 Daymark 和对方提交的 JSON。验证器检查固定条件、协议、保存的动作、模拟结果、用量记录与摘要。通过复核表明这份录制在公开任务上可以重建。15 条赛道的条件都已公开，两条迁移赛道也一样。私测需要为参与者保留未公开的新任务和分配条件，详见[独立盲测流程](../benchmarks/holdout/BLIND.zh-CN.md)。
