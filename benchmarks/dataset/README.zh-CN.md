# DaymarkBench 公开样本

[English](README.md) · [英文数据卡与读取示例](card.md)

## 直接读取发布包

从 GitHub 的 **v2.0.0rc1** 发布页[下载 DaymarkBench-Public-Observations.zip](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-Public-Observations.zip)。
先将整个 ZIP 的 SHA-256 与[该版校验清单](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-2.0.0rc1-SHA256SUMS.txt)中同名文件的值核对。
包内清单的 `data_sha256` 只涵盖数据文件，与 ZIP 的校验值不同。

在下载目录用 Python 3.10 或更高版本运行以下代码，无需解压或安装第三方库，即可分别读取 **58 条开发样本**和 **116 条公开测试样本**。

```python
import json
from zipfile import ZipFile

with ZipFile("DaymarkBench-Public-Observations.zip") as archive:
    manifest = json.loads(archive.read("manifest.json"))
    if manifest["version"] != "2.0.0rc1":
        raise ValueError("Expected DaymarkBench 2.0.0rc1")
    rows = {"validation": [], "test": []}
    for suite in manifest["protocols"]:
        for split, batch in rows.items():
            with archive.open(f"data/{suite}/{split}.jsonl") as stream:
                batch.extend(json.loads(line) for line in stream)

counts = {split: len(batch) for split, batch in rows.items()}
assert counts == manifest["rows_per_split"] == {"validation": 58, "test": 116}
print(counts)
row = rows["validation"][0]
turns = json.loads(row["context_json"])
current = json.loads(row["observation_json"])
```

`turns` 是此前的观察和动作，`current` 是这次决策能看到的输入。每条样本应使用独立会话。

## 用 SDK 核对和读取

安装 [2.0 候选版 wheel](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/daymarkbench-2.0.0rc1-py3-none-any.whl) 后，第一条命令核对原包并列出各套任务的样本数，加 `--json` 可以输出机器可读的清单。第二条读取 Personal 的第一条开发样本。

```console
daymark observations DaymarkBench-Public-Observations.zip
daymark observations DaymarkBench-Public-Observations.zip --suite personal --index 0
```

```python
from daymark.observations import describe, load

archive = "DaymarkBench-Public-Observations.zip"
print(describe(archive)["rows_per_split"])
examples = load(archive, suite="personal", split="validation")
print(len(examples), examples[0]["observation"]["day"])
```

示例会读到 10 条样本，第一条停在第 2 天。`context` 和 `observation` 已分别解析成列表和字典，同时保留编号、任务、协议和分组信息。每行单独开始一次会话。省略 `suite` 时先按任务名字母顺序读取，再按文件中的行序排列。默认读开发集，公开测试集用 `split="test"`。

SDK 会先核对整个 ZIP 是否与 1.9.0 或 2.0.0rc1 公开的文件完全一致。重新压缩会改变字节，请用原始下载包。较早四套任务的 96 条样本均保留。要按动作的实际后果给策略计分，请运行[模拟器](../../docs/sdk.zh-CN.md)。

## 从源码重建

在对应版本的源码根目录运行以下命令。导出器只用 Python 标准库，离线运行，无需账号、模型或外部数据。

```sh
python -m benchmarks.dataset --out daymark-public
python -m benchmarks.dataset --verify daymark-public
```

请选择尚不存在的输出目录。第一条命令生成并校验整个目录，第二条命令在内存中重建同一版本，逐个比较目录结构和文件内容。请在添加仓库元数据或本地缓存前核验。两条命令都会输出数据版本、行数、全量指纹和旧版子集指纹。

如需按文件读取 JSON Lines 或使用 Hugging Face Datasets，可在解压或导出后的目录中运行[读取示例](card.md#read-a-row)。直接读取 JSON Lines 只需 Python。使用 `datasets==5.2.0` 和 `pyarrow==27.0.0` 在本地分别加载默认配置与七个单独配置，两种方式都逐条核对了全部 174 条样本。

## 候选版 2.0.0rc1

导出目录含英文数据卡 `README.md`、MIT 许可证 `LICENSE`、校验清单 `manifest.json`，以及 `data/<suite>/` 下共 14 个 UTF-8 JSON Lines 文件。可以分别加载七个套件，也可以通过 `default` 一次加载全部 **174 条**样本。各文件沿用 [`public-observations-1`](card.md#fields) 的六个字符串字段。

| 配置 | 开发集种子 | 公开测试集种子 | `validation` 条数 | `test` 条数 |
| --- | --- | --- | ---: | ---: |
| `delegation` | 191000–191007 | 191100–191115 | 8 | 16 |
| `proactive` | 192000–192007 | 192100–192115 | 8 | 16 |
| `lifelong` | 193000–193007 | 193100–193115 | 8 | 16 |
| `twin` | 194000–194007 | 194100–194115 | 8 | 16 |
| `personal` | 195000–195009 | 195100–195119 | 10 | 20 |
| `journey` | 196000–196007 | 196100–196115 | 8 | 16 |
| `holdout` | 197000–197007 | 197100–197115 | 8 | 16 |
| `default` | 七套合并 | 七套合并 | **58** | **116** |

- Personal 覆盖十个领域，每个领域有一条开发样本、两条公开测试样本。第 1 天按字典序选公开菜单中的最后一个服务名，执行一次只读查询，样本止于第 2 天收到回执。
- Journey 记录第 4 天首次主动任务前的九次决策。第 2 天给八份报价统一预测 0.5，只请用户复核第一项，不购买升级。周联系余额由四次减至三次。
- Holdout 只使用公开的 `dev` 园艺和 `public` 归档任务。样本止于 `raw` 模式第一阶段，不含后续反馈、可行性标记或私有试题。

## 与 1.9.0 版的兼容性

前四套的八个数据文件与 GitHub 1.9.0 发布包逐字节相同，原有 96 个样本 ID 保持不变。
每个种子只生成一条样本。连续任务直接记录代理收到的公开输入，Twin 使用与运行时相同的公开观察生成函数。文件内按内容标识排序。

旧版清单用 `rows_per_suite[split]` 表示所有套件共同的行数。新版各套件大小不同，改用
`rows_per_suite[suite][split]`，合计行数见 `rows_per_split[split]`。
两类指纹均先求每个数据文件的 SHA-256，再把相对路径与摘要的映射按键排序，编码为紧凑 JSON 后计算 SHA-256。

| 清单字段 | 数据 SHA-256 |
| --- | --- |
| `legacy.data_sha256` | `740b8045ddbad68599f286b4af355db4147e362ff47cc56a69c3bc8056483984` |
| `data_sha256` | `737b269bee3459ed84bdd394a351a6363d7cb1076332d634d4b9c20db748e473` |

开发集和测试集均公开，适合检查输入适配与历史上下文。历史动作固定，无法单凭这些样本给完整任务打分。完整评测须运行模拟器，让代理的操作影响后续状态。Twin 的历史选择和当前报价均为虚构，不能据此判断对真实个人的预测能力或代理权限。
