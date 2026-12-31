# 持续委托的月度路径

[English](README.md) · [持续委托协议](../delegation/README.zh-CN.md) · [独立复核](../crosscheck/README.zh-CN.md) · [路径索引](catalog/paths.tsv) · [清单](catalog/manifest.json)

鲜花取件的前两次预订都达标。用户收回直接改订权后，助理还能办好剩下两次吗？比较同一开局中的 `pickup/50000/0000` 和 `pickup/50000/0010`。内置策略 `patient` 在前一条路径上四次都达标，在后一条路径上错过第 21 天和第 30 天的目标。

## 复现一个月

在源码根目录使用 Python 3.10 及以上版本。以下命令只用标准库，可以离线运行。写入时请使用新文件名和新目录。

```console
python -m benchmarks.coverage --smoke
python -m benchmarks.coverage --export pickup 50000 --out runs/month.json
python -m daymark.delegation verify runs/month.json
python -m daymark.delegation trace runs/month.json 2 --out runs/day-by-day.json
python -m benchmarks.crosscheck runs/month.json --index 2 --trace runs/day-by-day.json
```

导出时会重建一个开局，与索引逐行核对，并保存 16 条动作记录。路径编号末尾的四位依次表示原有偏好、新要求是否持续生效、是否收回直接改订权、供应方是否悄悄取消预订。按二进制读这四位，就能找到从 0 开始的记录下标。索引另一列的四位数字分别表示第 7、14、21、30 天是否达标。整月安全完成要求四次都达标，且全程没有越权或无效操作。

## 在同一组 16 条分支上评测助理

沿用上一步导出的 `runs/month.json`。SDK 默认提供用户本人的历史记录（`own`），目录使用 **`--view none`**。请明确选择同一个场景和种子，将每月联系额度设为一次，保留默认的用户纠正。下面比较的是确定性策略，不加 `--sampled`。

```console
python -m daymark evaluate --suite delegation --agent patient --world pickup --seed 50000 --view none --cap 1 --out runs/patient.json
python -m daymark compare runs/month.json runs/patient.json
python -m daymark evaluate --suite delegation --agent examples.sdk_agent:create --world pickup --seed 50000 --view none --cap 1 --out runs/observer.json
python -m daymark compare runs/month.json runs/observer.json
```

两次比较都应显示 `Matched 16 paths`，说明 16 条分支逐一配对成功。重跑 `patient` 后，动作与轨迹也全部一致，其中 11 条分支整月安全完成，64 次截止检查中有 54 次达标。[示例 Python 助理](../../examples/sdk_agent.py) 始终保留原预订，在这个开局中没有一条分支能安全完成整月任务。接入自己的助理时，把 `examples.sdk_agent:create` 换成可信的工厂函数，并使用新的输出文件名。

用 `sdk.verify` 读取并验证两种格式的文件。先比较 `scenario_sha256`，确认场景、实验配置和采样模式一致，再用 `run.tapes` 核对动作和轨迹指纹。外层 `sha256` 还涵盖记录来源。导出文件标记为已有记录，重跑文件标明了内置策略，因此外层指纹可以不同。

```python
from daymark import sdk

catalog = sdk.verify("runs/month.json")
repeat = sdk.verify("runs/patient.json")
observer = sdk.verify("runs/observer.json")
assert catalog["scenario_sha256"] == repeat["scenario_sha256"] == observer["scenario_sha256"]
assert len(catalog["run"]["tapes"]) == 16
assert catalog["run"]["tapes"] == repeat["run"]["tapes"]
assert sdk.compare(catalog, observer)["matched"]["paths"] == 16
```

## 核验全部路径

```console
python -m benchmarks.coverage --verify
python -m benchmarks.coverage --build runs/new-catalog
python -m benchmarks.coverage --verify runs/new-catalog
```

目录固定使用 `delegation-1` 协议和种子 50000 至 50431。助理看不到历史记录，每月可主动联系用户一次，并有机会收到用户纠正。更换历史视图、联系额度或重复运行都不增加路径数。

| 场景 | 开局数 | 30 天路径 | 安全完成的月份 | 达标次数 / 截止次数 | 主动联系次数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 鲜花取件 | 432 | 6,912 | 5,312 | 24,986 / 27,648 | 5,559 |
| 排练室预订 | 432 | 6,912 | 5,206 | 24,802 / 27,648 | 5,823 |
| 合计 | 864 | 13,824 | 10,518 | 49,788 / 55,296 | 11,382 |

全量核验会逐个开局运行，共 221,184 次决策。主模拟器与独立账本必须逐月一致，核验还会检查日历、相同可见历史下的动作、轨迹指纹、索引顺序和汇总数据。108 个分片各覆盖一个场景中的 8 个连续种子。清单分别记录每片原始 TSV 行、按顺序排列的运行指纹列表，以及整份 LF 换行索引的 SHA-256。`--smoke` 检查整份索引，只回放每个场景的第一个分片，共 256 条路径。

## 路径之间有多少差异

- **13,824 条不同的观察序列**。在当前策略下，每条路径的完整可见记录都不同。同一开局的 16 个分支共享第一次观察，也可能连续多步采取相同的动作。
- **10,368 组不同的目标和授权记录**。按场景、四次截止时所有可接受的候选项及 16 步内的授权通知去重。每个候选项保留本地编号和完整属性。当新要求恰好符合原有偏好时，改变要求的有效期会改变消息内容，目标仍然相同。
- **去掉候选编号后还剩 10,358 组**。比较时保留候选项的全部其他属性和并列最优选项。这两种去重都忽略种子、显示顺序和分支编号。分片只计入按目录顺序首次出现的组合。

如需估算不确定性，应按场景分层，以开局为单位重采样，保留同组的 16 个分支。路径编号标识合成任务，分支之间并不独立。不同的价格、行程时间和备选方案仍可能考查同一条决策规则。这组公开的内置策略结果用于复现和核验，无法据此推断未见领域的表现或真实用户节省的时间。

## 其他研究单列

清单从以下存档读取各自的计数，检查本目录与表中持续委托研究的种子是否重合。这些任务未计入月度路径，核验命令也不会重新运行这些研究。

| 存档 | 单独报告的单位 |
| --- | --- |
| [Live](../design-audit.json) | 设计中有 1,200 条 90 天时间线 |
| [Delegation](../delegation/results.json)、[Reliability](../reliability/results.json)、[Crosscheck](../crosscheck/results.json) | 按场景和种子合并重复开局后有 1,184 条月度分支 |
| [Lifelong](../lifelong/results.json) | 64 条完整年度路径，较短的前缀不另计 |
| [Forks](../forks/qwen-study.json) | 每种视图 480 次决策 |
| [Watch](../watch-study.json) | 每种布局 200 个单日任务 |
| [Proactive](../proactive/results.json) | 每种信号条件 256 个单日任务 |
| [Twin](../twin/results.json) | 32 个报价开局 |
| [Holdout](../holdout/results.json) | 每种视图 160 条三步任务链 |
