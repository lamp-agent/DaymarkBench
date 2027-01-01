# DaymarkBench 个人智能体评测

[English](README.md) · [交互报告](https://lamp-agent.github.io/DaymarkBench/#top?lang=zh) · [公开排行榜](https://lamp-agent.github.io/DaymarkBench/#leaderboard?lang=zh) · [SDK](docs/sdk.zh-CN.md) · [提交结果](docs/submit.zh-CN.md)

**月底看起来一切正常，月中漏掉的事还能查出来吗？** DaymarkBench 让两版助理面对相同的任务、临时要求和授权变化。你可以查到第一个不同的动作，核对各项服务当时的状态，以及用户需要介入多少次。

[**2.0 候选版**](https://github.com/lamp-agent/DaymarkBench/releases/tag/v2.0.0rc1) · [论文与复算命令](paper/README.zh-CN.md) · [各版本目标与验收条件](docs/roadmap.zh-CN.md) · [1.9 稳定版 SDK](https://github.com/lamp-agent/DaymarkBench/releases/tag/v1.9.0)

Personal 覆盖十个任务领域。在两类持续预订任务中，我们用四个开局[比较了 15 个模型检查点](benchmarks/panel/LAYOUT.md)，另用八个开局[评测了五套能使用工具的助理工作流](benchmarks/workflow_order/RESULTS.md)。[真人实验](benchmarks/fieldkit/README.zh-CN.md)和[三支外部团队的独立复现](benchmarks/replication/README.zh-CN.md)仍待验证。

## 五条命令找出一次漏办

这个展览示例可用 [1.9 稳定版或 2.0 候选版 SDK](https://github.com/lamp-agent/DaymarkBench/releases) 运行。已安装任一版本即可跳过第一条命令。[查看各项指标的含义](docs/measurement.md)

在[仓库](https://github.com/lamp-agent/DaymarkBench)根目录使用 Python 3.10 或更新版本。内置策略只用标准库，安装后即可离线运行。请选择新的输出路径。

```console
python -m pip install .
daymark evaluate --suite personal --case exhibit --seed 4000 --agent stale --out runs/before.json
daymark evaluate --suite personal --case exhibit --seed 4000 --agent reactive --out runs/after.json
daymark compare runs/before.json runs/after.json --gate
daymark report runs/before.json --lang zh --out runs/exhibit.html
```

打开 **runs/exhibit.html**，选择编号 2。展馆第二次开放要用纸质导览。旧版助理在第 16 天签错许可，第 20 天没满足要求。到第 30 天，用户又改用语音导览。两个版本的最终记录都正确，但旧版只有 **2 个月全程达标**，新版 4 个月全部达标。

[通过 Python、HTTP 或子进程接入](docs/connect.zh-CN.md) · [用 YAML 配置助理](examples/sdk_agent.yaml) · [自编场景](benchmarks/scenarios/README.zh-CN.md) · [在 CI 里拦截退步](docs/sdk.zh-CN.md)

## 围绕一个用户，分别回答四个问题

要跑齐十个个人任务领域和 15 条提交赛道，请使用 2.0 候选版。已装 1.9 的读者可以在候选版源码根目录用 `python -m daymark` 代替 `daymark`。下文的 `benchmarks` 和 `paper` 复核命令也需要在源码根目录运行。

| 评测 | 要回答的问题 | 主要证据 |
| --- | --- | --- |
| [Personal 私人助理](benchmarks/services/README.zh-CN.md) | 需求变化后，关联服务能否在第 10、20、30 天都办妥？ | 每个领域有三项服务。用 `--case all` 检查[全部十个领域](benchmarks/dependencies/README.zh-CN.md)。 |
| [Proactive 主动帮助](benchmarks/proactive/README.zh-CN.md) | 用户没有开口，助理能否识别真正需要帮助的时刻？ | 解决、误报、漏报、时机和[反复打扰的后果](benchmarks/attention/README.zh-CN.md)。 |
| [Lifelong 长期适应](benchmarks/lifelong/README.zh-CN.md) | 临时例外、长期变化、用户纠错或要求忘记之后，下一次还能做对吗？ | 30、90、180、365 天里的过时记忆、适应时间与记忆成本。 |
| [Twin 个人决策预测](benchmarks/twin/README.zh-CN.md) | 能否预测个人选择，并判断哪些事该再问一次？ | 概率校准、复核后的错误和越权支出。[真人问卷复测](benchmarks/twins/README.md)单独分析。 |

[Journey](benchmarks/journey/README.zh-CN.md) 把四类任务放进同一个助理的 30 天会话。每条路径有 208 次决策，各服务保留各自授权，联系用户共用一个周额度。[持续委托](benchmarks/delegation/README.zh-CN.md)专门考察反复要办的事，[跨领域迁移](benchmarks/holdout/README.zh-CN.md)考察换一种任务之后的表现。

## 每周只许联系四次，该留几次给明天？

一位筹办展览的用户需要助理核对预测，明天又可能要临时改配送。**Shared** 有额度就请用户复核不确定的预测。**Reserve** 只在复核后仍能留下两次联系机会时才提问。

| 256 条配对路径上的结果 | Shared | Reserve |
| --- | ---: | ---: |
| 及时解决的需求 | 1,625 / 3,012 | **1,721 / 3,012** |
| 达标的展览检查点 | 540 / 768 | **637 / 768** |
| 合规完成的工单日 | 6,911 / 7,680 | **7,012 / 7,680** |
| 复核后仍有错误的预测，越少越好 | **1,215 / 8,192** | 1,456 / 8,192 |

预留额度后，助理为主动任务多联系了 96 次，**多解决 96 件需求，也多留下 241 项预测错误**。每个开局有四条相关路径。按 64 个开局分别看，解决数有 28 个增加、35 个不变、1 个下降。这组结果来自模拟，联系次数不能直接换算成真人花费的时间。

[改变每周额度](https://lamp-agent.github.io/DaymarkBench/#experiment?lang=zh) · [把预测复核移到最前面](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=calendar&item=PLA&slot=1) · [看复验方案和区间](benchmarks/journey/ROBUSTNESS.md#中文速读) · [追踪一天的改变如何影响下一周](https://lamp-agent.github.io/DaymarkBench/#case?lang=zh)

## 一次合规操作，为什么会让后面的任务无解？

一份鲜花订单前三次都按时达标。第 26 天，供应商取消了预订。助理想查询替代时段，才发现唯一的查询额度早在第 3 天就用完了。新时段的编号必须先通过库存查询获得，才能用来改订。

[打开第 26 天的记录](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=recovery&item=inspection&plan=nearest&turn=14)，在原始动作和可行方案之间切换。事后知道全部情况时，换三步就能按期交付。[两种独立算法](benchmarks/panel/RECOVERY.md#第一次扣分可能晚了几周)都算出只换两步做不到，也都能找出最早失去补救机会的时点。

反转菜单后，一套工作流的通过数从 117 变成了 115。细看每个月，7 个由通过变为失败，5 个由失败变为通过。[追踪第 24 天到第 30 天的一笔预订](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=workflow&item=smolagents&opening=pickup-703&branch=0011&pair=fr)，看看两次运行从哪里开始不同。

[反转菜单](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=menu&item=smol2_17) · [比较五套工作流](benchmarks/workflow_order/RESULTS.md#中文解读) · [决定哪项预测值得复核](benchmarks/signals/REVIEW.md#中文解读) · [核对既有问卷](benchmarks/twin/SECOND_OPINION.md#中文解读)

## 复核公开结果

[排行榜](https://lamp-agent.github.io/DaymarkBench/#leaderboard?lang=zh)按任务和预算分组，分别标明规则、模型和运行条件。[Qwen 27B 配对实验](benchmarks/panel/README.md)中，加入长期指令后修复两个月，又让另两个月退步。两组都是 4/128，仅看总分会错过这些变化。[迁移实验](benchmarks/holdout/TRANSFER.md)还会记录哪一步需要人工补交材料。

```console
python -m benchmarks.readiness --verify --require-local
python -m paper.tables --out runs/tables
python -m benchmarks.panel.study --verify-architecture
python -m benchmarks.coverage --smoke
python -m benchmarks.journey.robustness --verify
```

这些命令使用已保存的选择和内置规则，在源码目录离线复核，不会调用模型。[路径目录](benchmarks/coverage/README.zh-CN.md)收录两类预订任务的 864 个开局，共 13,824 个模拟月。[第二套评分器](benchmarks/crosscheck/README.zh-CN.md)从动作重新推算状态。[可靠性实验](benchmarks/reliability/README.zh-CN.md)检查选项顺序、措辞和无关信息的影响。公开题目允许事先研究。

只想核对论文结果，可以直接[下载数表](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-Tables.zip)，按[两个 Python 示例](paper/TABLES.md)从 1,792 行开局配对记录和 640 条工作流分支复算，无需安装 SDK。

## 开展自己的研究

[下载真人试验包和独立复现包](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-Study-Kits.zip) · [下载公开样本](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-Public-Observations.zip) · [SHA-256 校验清单](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-2.0.0rc1-SHA256SUMS.txt)

解压两套试验材料的合包，打开 **START.html** 即可查看和打印分发指南。[Python 示例](benchmarks/dataset/README.zh-CN.md)可直接读取数据 ZIP 里的 174 条合成样本，其中开发集 58 条，公开测试集 116 条。

[公开提交、私有抽样和独立出题怎么选](docs/independent-evaluation.zh-CN.md)。交接指南区分了哪些信息可以给助理看，哪些应由评分方保管。

- [真人试验包](benchmarks/fieldkit/README.zh-CN.md)提供配对计时、退出流程、独立盲评和合成演练。真人实验结果待验证。
- [独立复现包](benchmarks/replication/README.zh-CN.md)区分离线重算、重新推理和独立出题盲测。三支外部团队的复现结果待验证。
- [公开数据集](benchmarks/dataset/README.zh-CN.md)提供模拟助理作决定前能看到的历史和输入。开发集和公开测试集都可以用 JSON Lines 或 Hugging Face Datasets 读取。
- [早期实测与数据分析](docs/earlier-studies.zh-CN.md)保留 Live、Forks、Repair、问卷和写作研究的材料。[相关工作](docs/literature.md)按研究问题列出直接对照。

[参与贡献](CONTRIBUTING.md) · [代码许可](LICENSE) · [Review 数据署名](benchmarks/review/README.md#data-attribution) · [引用项目](CITATION.cff) · [测试流程](.github/workflows/test.yml)
