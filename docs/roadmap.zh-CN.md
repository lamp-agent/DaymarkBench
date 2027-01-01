# 从一次委托到共用日程的个人助理

[English](roadmap.md) · [验收记录](../benchmarks/readiness.json) · [论文导读](../paper/README.zh-CN.md) · [查看实验](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh)

**2.0.0rc1 是候选版。** [1.9.0 稳定版 SDK](https://github.com/lamp-agent/DaymarkBench/releases/tag/v1.9.0) 可单独安装。候选版补齐了成对的模型实测、可复算论文和两套交接材料。真人实验与三支外部团队的独立复现仍待验证。

## 各阶段要回答什么问题

下表是开发阶段。1.3 到 1.8 的成果随 1.9 和 2.0 候选版陆续交付，实际发布过的版本见 [GitHub Releases](https://github.com/lamp-agent/DaymarkBench/releases)。

| 阶段 | 研究问题 | 查看证据 |
| --- | --- | --- |
| 1.3 持续委托 | 供应商取消订单、用户收回权限后，助理还能按期完成多次交付吗？ | [预订任务](../benchmarks/delegation/README.zh-CN.md)、[会话对照](../benchmarks/systems/README.md)、[五套工具工作流](../benchmarks/workflows/README.zh-CN.md)、[重复采样](../benchmarks/panel/DRAWS.md)。 |
| 1.4 评测可靠性 | 反转菜单、改变措辞或换到陌生任务后，原结论还成立吗？ | [扰动对照](../benchmarks/reliability/README.zh-CN.md)、[独立账本](../benchmarks/crosscheck/README.zh-CN.md)、[迁移](../benchmarks/holdout/TRANSFER.md)、[公开与保密评测](independent-evaluation.zh-CN.md)。 |
| 1.5 主动助理 | 什么时候应查第二个信息源、打扰用户、代办或继续等？ | [需求与误报](../benchmarks/proactive/README.zh-CN.md)、[反复打扰](../benchmarks/attention/README.zh-CN.md)、[会址变化](../benchmarks/connections/RESULTS.md)。 |
| 1.6 长期适应 | 纠正能保留多久？要求忘记后还有残留吗？重新授权后会用吗？ | [全年工单](../benchmarks/lifelong/README.zh-CN.md)、[记忆窗口](../benchmarks/lifelong/TRADEOFFS.md)、[延迟复权](../benchmarks/lifelong/delay.json)。 |
| 1.7 个人决策预测 | 哪些个人信息能改善预测？什么答案值得再问一次？ | [预测与付款授权](../benchmarks/twin/README.zh-CN.md)、[跨服务信息](../benchmarks/signals/REVIEW.md)、[既有问卷](../benchmarks/twin/SECOND_OPINION.md)。 |
| 1.8 真人评测 | 算上复核、纠错和接管，使用助理还能省下多少时间？ | [试点设计](../benchmarks/human/PLAN.md)和[主持工具包](../benchmarks/fieldkit/README.zh-CN.md)可用。招募和真人结果待验证。 |
| 1.9 开放评测 | 其他开发者能否接入、复核差异并提交自己的结果？ | [SDK](sdk.zh-CN.md)、[提交格式](submit.zh-CN.md)、[自建场景](../benchmarks/scenarios/README.zh-CN.md)、[数据导出](../benchmarks/dataset/README.zh-CN.md)、[复现包](../benchmarks/replication/README.zh-CN.md)。 |
| 2.0 共同评测 | 几项任务共用一个人的联系额度，办好一件事会耽误哪件事？ | [共同日程](../benchmarks/journey/README.md)、[同开局对照](../benchmarks/journey/ROBUSTNESS.md)、[论文](../paper/README.zh-CN.md)、[外部交接](../benchmarks/replication/REVIEW.md)。 |

## 候选版验收

| 项目 | 目标 | 当前证据 |
| --- | ---: | --- |
| 核心评测 | 4 套 | Personal、Proactive、Lifelong、Twin。Journey 在同一份 30 天日程中运行四套任务，每条路径 208 次决策。 |
| 任务领域 | 至少 10 个 | [10 个生活与工作领域](../benchmarks/dependencies/README.zh-CN.md)，各有自己的服务规则和三个交付日。 |
| 模拟服务 | 至少 20 个 | 个人任务 30 个可独立改写的服务，主动任务 4 个，长期任务 3 个。按各套协议内的服务计，后两套各含一个状态和规则不同的包裹服务。 |
| 可复算长期路径 | 至少 10,000 条 | [13,824 条月度委托路径](../benchmarks/coverage/README.zh-CN.md)，来自两类预订任务的 864 个开局，每个开局 16 条相关分支。 |
| 最长模拟周期 | 365 天 | [长期工单](../benchmarks/lifelong/README.zh-CN.md)覆盖 30、90、180 和 365 天。 |
| 已评测模型 | 至少 15 个 | [15 个模型检查点](../benchmarks/panel/LAYOUT.md)各跑两种菜单。27B 生成受约束回答，另外 14 个模型比较候选字母的下一词元分数。 |
| 完整助理系统 | 至少 5 套 | [5 套工具工作流](../benchmarks/workflows/RESULTS.md)共用本地模型，各自管理记忆、工具和审核。[菜单对照](../benchmarks/workflow_order/RESULTS.md)另用 8 个开局。 |
| 技术论文 | 至少 1 篇 | [1 篇技术论文](../paper/README.zh-CN.md)和图表重建命令。 |
| 开源 SDK 稳定版 | 1 个 | [1.9.0](https://github.com/lamp-agent/DaymarkBench/releases/tag/v1.9.0) 提供 Python wheel。 |
| 公开排行榜 | 1 个 | [在线查看](https://lamp-agent.github.io/DaymarkBench/#leaderboard?lang=zh)，开放 [15 条提交赛道](submit.zh-CN.md)。 |
| 已完成的真人实验 | 至少 1 项 | **0**。[试点包](../benchmarks/fieldkit/README.zh-CN.md)可用合成数据演练。 |
| 独立复现团队 | 至少 3 支 | **0**。[复现包](../benchmarks/replication/README.zh-CN.md)提供独立运行和回传流程。 |

在源码根目录用 Python 3.10 或以上版本运行。

```console
python -m benchmarks.readiness --verify --require-local
python -m benchmarks.readiness --verify --require-final
```

第一条核对验收记录、成对归档和本地交付条件，路径目录采用抽样回放。完整回放可运行 `python -m benchmarks.coverage --verify`。第二条在任何一项待验证时返回退出码 **1**。验收文件变化或输入有误时返回 **2**。[发布记录](../benchmarks/publication/README.md)留存稳定版安装包和当时的榜单摘要。在线榜单可继续增加条目。

验收脚本也会重建两套交接包和公开输入，在隔离的 Python 进程里运行包内演练。要检查实际分发的附件，可在新目录里生成整套材料，再重建一份逐字节对照。核对范围包括两套包、数据集、离线网站、论文、数表和验收记录。另按[论文导读](../paper/README.zh-CN.md)核对 PDF 和配图能否从源码重新生成。

```console
python -m benchmarks.distribution --out runs/materials --complete
python -m benchmarks.distribution --verify runs/materials --complete
```

下载发布页的 21 个附件后，也可以在干净的 Git 检出目录里[一次核对整次发布](../benchmarks/publication/README.md#核对公开发行版)。这一步会一并检查源码压缩包、六份独立报告、SDK 安装包和校验清单。

## 什么时候能发布正式版

1. **完成一项真人实验。** 招募前确定私有方案、联系渠道、授权范围和停止规则，单独保存名单摘要。按平衡顺序开展配对任务，保留退出、纠错和接管情况，完成独立盲评和预定分析。无论结论是否有利都要记录。既有问卷只能回答预测问题。
2. **收到三支独立团队的复现材料。** 事先约定同一版材料和各自层级。L1 回放已存选择，L2 重新推理，L3 使用独立作者保密出题。保留失败与差异，在接收端重新计算，核对团队独立性和授权公开范围。同一团队多次运行仍算一支。
3. **更新验收记录。** 只公开获准披露的汇总，记录已审核的研究和各支团队的实际结果，重建验收清单。全部条件通过后再发 2.0 正式版。研究是否完成和结果是正是负分开报告。
