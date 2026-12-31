# 真人试点离线包

[English](README.md) · [试测设计与计分](../human/README.zh-CN.md) · [预登记清单](../human/PLAN.zh-CN.md)

把核查、纠错、接手和等待都算上，允许使用助理能少花多少人工时间？每人完成两组配对预订题，按区组平衡题本和先后顺序。每份交付都要通过四项程序检查和对应的独立盲评。

主持人接收 **DaymarkBench-Human-Pilot.zip** 和 **DaymarkBench-Human-Pilot.sha256**。包内只有虚构题目与合成演练，没有真人作答或真人省时结果。

## 打开发布包

1. 对照发布的 SHA-256 校验值核对 ZIP。解压至代码仓库以外的私有目录。打开 **START.html**，可切换中英文，起始页可打印为一张 A4 纸。
2. 参与者演练、盲评演练和合成报告都能直接在浏览器中打开。参与者题本没有参考答案，盲评演练使用另一套候选。合成报告基于固定案例，练习操作不会改写它。
3. 主持人在含 `pilot.py` 的目录运行 `python pilot.py check`，核对内容清单并复算合成报告。只需 Python 3.10 或以上版本。无需下载仓库、安装依赖或模型，也不用注册账号或联网。

| 材料 | 分发范围 |
| --- | --- |
| `START.html`、`host/`、`plans/`、`source/`、`pilot.py`、`MANIFEST.json` | 仅主持人 |
| `practice/participant.html`、`practice/reviewer.html` | 仅练习，各自只接收本角色页面 |
| `practice/report.html`、`practice/summary.json` | 主持人查看计分示例 |
| `handouts/participant.html` | 参与者，另附本人的单份题本与现场说明 |
| `handouts/reviewer.html` | 独立评审，另附新生成的盲评页与现场说明 |

## 演练交接

评审看不到分组、耗时和身份。参与者本人知道哪一题允许使用助理，主持人掌握分配名单。三方材料分别保管。每次演练沿用相同的公开题本，请使用单独的工作目录，避免混入上次练习的文件。

检查未通过时，请查阅 `host/guide.html` 的错误码说明。`PILOT_WITHDRAWN` 表示应停止本组分析并执行撤回流程。请勿替换缺失记录或改写同意状态。

打开 `host/guide.html` 查看完整步骤。主持人可以生成四份合成题本，收回演练记录后生成新的独立盲评页。每步都带上 `--practice`，输出放在包外的私有目录。第一份题本与起始页链接的练习文件一致。

```console
python pilot.py prepare --practice --out ../drill
python pilot.py inspect ../drill --practice
```

## 发起正式试测前

按场所要求确定审查、招募和同意流程。明确撤回请求由谁处理、文件与备份保存多久、哪些汇总能公开。入组前通过 `host/plan.html` 填写 13 项现场决策，把下载的私有 `plan.json` 移至包外并封存。每个区组分配四人，人数和停止条件由组织者事先确定。

```console
python pilot.py prepare --plan ../private/plan.json --out ../private/pilot
python pilot.py inspect ../private/pilot --plan ../private/plan.json
```

分发前请对照原始分配时保存的名单摘要。`inspect` 只读核对原方案和每份外发题本，不打开参与者交回的记录。

由现场另行提供并说明获准使用的助理。工具包不会联络参与者或调用模型。每人只拿到自己的题本。分配名单、身份对应表、作答与评审文件均须私下保管。依主持说明完成收集、盲评、核算与复核。缺失或撤回时停止整组出分。每题人工限时 8 分钟，总用时限时 12 分钟。只在报告范围内所有交付均通过时计算实际净省时。

`host/longitudinal.html` 提供次日、第 7 天和第 28 天的独立回访设计，需要另行确定方案并征求同意。四题试测只测量当场投入。

## 从源码生成

在仓库根目录运行。请选用一个全新的目录，里面只存放两个发布文件。

```console
python -m benchmarks.fieldkit --out ../pilot-release
python -m benchmarks.fieldkit --verify ../pilot-release
```

生成器只打包列明的源码、研究材料和已核对的合成示例，固定时间戳和归档信息。校验时与当前源码生成的两个文件逐字节比对，再在隔离的 Python 进程中检查解压件。随包附有源码许可。
