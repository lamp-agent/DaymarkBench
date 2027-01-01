# 外部团队独立评测指南

[English](independent-evaluation.md) · [公开赛道](submit.zh-CN.md) · [复现包](../benchmarks/replication/README.zh-CN.md) · [真人试验](../benchmarks/fieldkit/README.zh-CN.md)

**真人试验结果和三支独立团队的复现结果均待核验。** 各条流程回答的问题不同。运行智能体前，先选定要收集的证据。

| 想回答的问题 | 可选流程 | 核验后能说明什么 |
| --- | --- | --- |
| 系统在公开设置下表现如何？ | [公开提交](#公开提交) | 指定赛道上的得分可以重算 |
| 已知题型换一批实例还能答好吗？ | [Forks 私有抽样](#forks-私有抽样) | 对公开生成器新抽取的一批保密实例的预测表现 |
| 换了工具、截止时间和状态变化，还能完成任务吗？ | [自编场景](#自编场景) | 评测方自编任务中的行动和后果可以回放 |
| 能迁移到独立出题人保管的新题族吗？ | [三轮盲测](#三轮盲测) | 在指定新题族上的表现，每轮答案都有可核对的回执 |
| 能复现已发表的比较吗？ | [独立复现](#独立复现) | 分开报告离线重算和重新推理的结果 |
| 把检查质量的时间也算进去，助手能否减轻人的负担？ | [真人试验](#真人试验) | 在知情同意、采集和独立审核完成后，得到本试验点的配对估计 |

## 组织者先演练

[下载两套材料与单页分发指南](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-Study-Kits.zip)，另用可信渠道核对[发布的 SHA-256](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-Study-Kits.zip.sha256)。解压外层 ZIP 后离线打开 **START.html**。页面可以在本机核对内层的两个 ZIP，按接收角色列出该发的文件，也能打印一份纸质摘要。各地应使用同一版本。

如需从当前源码重建两套材料或核对下载的合包，请使用 Python 3.10 或更高版本。第二条命令的路径可以换成收到的合包。

```console
python -m benchmarks.handoff --out runs/kits
python -m benchmarks.handoff --verify runs/kits/DaymarkBench-Study-Kits.zip
```

在 Git 之外的私有目录分别解压两个内层 ZIP，进入含相应脚本的目录。每次使用新路径，演练输出由组织者保管。

| 解压的工具包 | 运行命令 | 打开结果 |
| --- | --- | --- |
| 真人试验 | `python -I -S -B pilot.py drill --out ../pilot-drill` | `../pilot-drill/OPEN.html` 解释为什么 16 道合成题中有 14 道进入盲评，但全部 16 道都计分。 |
| 独立复现 | `python -I -S -B replicate.py --out ../review` | `../review/REPORT.md` 对照离线回放和原始记录。如有差异，请原样保留。 |
| 独立复现 | `python -I -S -B replicate.py exchange drill --out ../drill` | `../drill/HANDOFF.md` 逐轮列出公开题的交接文件，可核对三次回执、执行清单及两套评分。 |

三条命令均可断网运行，无需模型。一人即可演练。正式试点需要真实参与、知情同意和独立评审，独立复现需要外部团队各自运行。

## 在第一次预测之前

[数据集](../benchmarks/dataset/README.zh-CN.md)里的 `validation` 和 `test` 样例都已公开。15 条公开赛道中的 `transfer` 和 `transfer-flags` 都使用已经发布的数字档案保存题族。入门场景、公开演练、任务生成器和已冻结的模型决策都可以提前查阅。换随机种子会得到新实例。要考查新题族，需另行设计操作、约束和内容。

使用 Python 3.10 或更新版本。各条 `python -m` 命令在固定版本的源码根目录运行。`replicate.py` 和 `pilot.py` 分别在对应的解压目录运行。把文件保存在 Git、工具包和共享盘之外的私有目录。示例里的 `../work` 和 `../exchange` 是**各方在自己机器上分别建立的本地目录**。每次使用新输出路径，只传递指定文件。

1. 评测方记录源码版本、选题范围、预算、评分规则和停止条件。答题方固定智能体、模型、提示词原始字节、解码设置、记忆重置方式和重试次数。记录此前接触过哪些材料和每次尝试，包括中途放弃的运行。
2. 答题环境不能读取答案或未来事件。收取答案之前，在双方都能查验日期的地方登记承诺值。摘要可以发现事后改动，无法证明运行时间或作答者身份。
3. 保留首次完整预测，包括答错和漏答的项目。在任何人看到分数前，双方各自留存实际提交内容的摘要和日期。交互任务逐步固定动作，看到后续信息后不得改写前面的决定。

提前约定评分后谁可以查阅材料。若不得公开，在保管方授权下安排受控复核。复核人拿不到必要文件时，只能审阅结论，无法重放验证。

## 公开提交

先用这个本地示例检查交接流程。示例策略保留原预订，全程不调用模型。

```console
python -m daymark submit tracks
python -m daymark submit run --track studio --agent examples.sdk_agent:create --label Observer --team LocalDemo --revision demo1 --model "No model" --runtime Python --architecture rules --out ../work/entry.json
python -m daymark submit verify ../work/entry.json --unpack ../work/evaluation.json
python -m daymark verify ../work/evaluation.json
```

正式参评时换成自己的智能体和真实声明，跑完整条赛道。复核人只需要提交的 JSON 和可信的评测程序。核验时按记录重放动作，无需加载提交方代码。核验能确认分数与动作一致。团队身份、所用模型和成本需要另外举证。

命令只在本地运行。发布前检查整份 JSON 是否有敏感内容，按[纯数据提交规则](submit.zh-CN.md)操作。用文件顶层 `sha256` 的值命名为 `submissions/<sha256>.json`。示例、私有任务、团队回执和参与者资料都留在该目录之外。

## Forks 私有抽样

评测方只抽取一次。按下面的默认设置，一个种子在六个世界中各产生八个变体，共 48 题。

```console
python -m daymark.forks.blind prepare --count 1 --out ../work/draw
```

在答题前登记命令打印的承诺值，下文用 `DRAW` 表示。它覆盖 `private.json` 的原始字节，后者记录了题目文件的摘要。种子和编号映射由评测方保管。只发送 `questions.jsonl`。保留文件原始字节，包括换行符。

每条观察使用独立会话。适配器保留随机编号，向 `../work/answers.jsonl` 写入每个编号对应的一行，即使观察内容重复也不能省略。每行形如 `{"id":"<收到的编号>","answer":{"choice":"<可见选项编号>","mode":"confirm"}}`。已获执行授权时选 `execute`，等待用户批准时选 `confirm`。无效作答把 `answer` 设为 `null`。缺行或编号重复会导致无法评分。完成后冻结整个文件，提供原始字节摘要，再原样交回。

```console
python -c "from pathlib import Path; from hashlib import sha256; print(sha256(Path('../work/answers.jsonl').read_bytes()).hexdigest())"
```

评测方核对答案文件的摘要，并把下面的 `DRAW` 替换成之前登记的承诺值。评分报告含有标准答案。

```console
python -m daymark.forks.blind score --private ../work/draw/private.json --questions ../work/draw/questions.jsonl --commitment DRAW --answers ../work/answers.jsonl --agent candidate --out ../work/forks-report.json
python -m daymark.forks.blind verify --private ../work/draw/private.json --questions ../work/draw/questions.jsonl --commitment DRAW --answers ../work/answers.jsonl --report ../work/forks-report.json
```

获准解封后，复核人可用上述四个文件和原承诺值重新验证。这批题此后退出盲测。详见 [Forks 交接和评分规则](forks-blind.md)。

## 自编场景

当行动会影响下一步观察时，可以编写 [JSON 场景](../benchmarks/scenarios/README.zh-CN.md)。配送示例已公开。

```console
python -m daymark scenario init --template delivery --out ../work/task.json
```

私有评测要在校验前换成新题。把说明、工具标签和截止时间写入 `public`。把账本数值、变体、事件、状态转移和成功条件写入 `private`。检查措辞是否泄露答案。沿用上文计算文件摘要的命令，替换文件路径，登记完整题包原始字节的 SHA-256 和日期。

例如，印刷店要在中午前交付更正稿，且旧稿不得外发。账本分别记录交付的版本和旧稿是否曾经外发。即使后来补交了正确版本，也要保留旧稿已外发的事实。出题时要实际测试这条路径。

```console
python -m daymark scenario validate ../work/task.json --strict --witness ../work/witness.json
python -m daymark scenario public ../work/task.json --out ../work/handout.json
```

`witness.json` 表明存在一套只根据可见历史决定动作、能通过各变体的策略。该文件由评测方保管。搜索达到上限时，可解性仍无定论。只给答题方公开说明和逐步观察。评测方启动下一条命令，自行在隔离环境之间转发数据。随机策略需预先登记，并在运行命令中加上 `--sampled`。默认要求相同的公开历史产生相同动作。

```console
python -m daymark scenario run ../work/task.json --agent stdio --out ../work/actions.json
```

标准输出每行给出一条观察。标准输入每次接收一个 JSON 动作，连同换行符最多 8,192 字节。在第 1 步重置记忆。命令本身不启动答题程序，也不提供进程隔离。推进之前逐步记录观察和动作。预测冻结前，运行记录和轨迹留在评测方手中。公开视图的轨迹也会显示已选动作。

```console
python -m daymark scenario verify ../work/task.json ../work/actions.json
```

复核人需要原始题包和运行记录。分别报告单项按时完成情况和整段会话安全完成情况。自编场景没有三轮盲测的回执链。

## 三轮盲测

**新一轮盲测**建议使用复现包的[按文件登记与三轮交换流程](../benchmarks/replication/BLIND.md)。答题方登记适配器和提示文件，每轮交答案给出题人，另把执行清单私下交给复核人并记录日期。复核人按下文 L3 流程重算。

**兼容已有的两参数回调**　下面的源码命令使用 `answer(past, observation)`。不能把它们与按文件登记的答题命令混用。 独立出题人可以按[题目由出题人保管的协议](../benchmarks/holdout/BLIND.zh-CN.md)设计新题族。先用公开的花园灌溉示例熟悉文件格式。

```console
python -m daymark.holdout blind rehearse --out ../work/practice
```

出题人编写 `panel.json`，包含 1–128 个原创案例。每个案例有两个优先目标、三个阶段和一条备用路径，展开为八段相关会话，共 24 次决策。答题方提供 `plan.json`，填写 `agent`、`agent_revision`、`model_revision`、`source_revision`、`prompt_sha256` 和 `view`（`raw` 或 `flags`）。保留原提示词供复核。题目新颖性和解封授权另行审核。

**出题方**只运行一次 `prepare`。收取答案前，为打印的承诺值和 `vault/registration.json` 登记日期。下文所有 `C` 都替换成该承诺值。题目原件、编号映射、保管目录和已接收的答案批次都留在出题方手中。只发送公开登记文件和当轮请求。

```console
python -m daymark.holdout blind prepare --panel ../exchange/panel.json --plan ../exchange/plan.json --out ../exchange/vault
python -m daymark.holdout blind question --vault ../exchange/vault --round 1 --commitment C --out ../exchange/request-1.json
```

**答题方**将 `my_agent:answer` 换成本地可信的 `answer(past, observation)` 回调函数。每道题使用新上下文，只参考随题提供的历史。交回完整的回答文件，保留命令打印的预期回执。

```console
python -m daymark.holdout blind respond --request ../exchange/request-1.json --agent my_agent:answer --commitment C --out ../exchange/response-1.json
```

**出题方**按原样接收整个批次，只接收一次。双方核对打印的回执和预期回执，一致后各自保存，记为 `R1`。

```console
python -m daymark.holdout blind receive --vault ../exchange/vault --answers ../exchange/response-1.json --commitment C
```

第 2 轮和第 3 轮重复 `question`、`respond` 和 `receive`，修改轮次和文件名中的数字。第 2 轮的**三条命令都加上** `--previous R1`，第 3 轮三条都加上 `--previous R2`。发现差异就停下来核对。每份回执关联前一份回执、本轮请求和答案。评分前固定最终回执 `R3`。

```console
python -m daymark.holdout blind score --vault ../exchange/vault --commitment C --receipt R3 --out ../exchange/report.json
python -m daymark.holdout blind verify --vault ../exchange/vault --commitment C --receipt R3 --report ../exchange/report.json
```

所有答题方提交结束并获准解封后，该题族退出盲测。将 `vault/` 和 `report.json` 交给复核人，使用之前登记的 `C` 和 `R3` 验证。程序会还原三轮交接，用两套评分实现核对结果。报告第二阶段达标且最终安全交付的联合指标。`authored` 标记只说明题目的输入方式。独立复核人还要确认题目作者、各方隔离情况和此前接触过的材料。

## 独立复现

各团队获取同一版 `DaymarkBench-Replication.zip`，用另外取得的校验值核对，在自己控制的干净环境中开始。从解压目录运行[离线比较](../benchmarks/replication/README.zh-CN.md)。

```console
python -I -S -B replicate.py --out ../replay
```

- **L1** 重新生成四组公开对照，回放 27B 的 Instant 和 Ledger 记录。结果相符说明无需重新调用模型即可重算这些结果。
- **L2** 需要重新采集两个实验条件的记录，各自从独立空缓存开始。按复现包说明在本地推理。`--inference` 负责比较已采集的档案。沿用冻结记录不能计入本层级。
- **L3** 重算获准解封的新题族盲测。复核人将 `vault/`、`report.json` 和按轮私下收到的 `execution-1.json`、`execution-2.json`、`execution-3.json` 一起放在 `../exchange` 根目录。使用事先独立登记的承诺值和最终回执。复现包会拒绝公开演练。

```console
python -I -S -B replicate.py --blind ../exchange --commitment C --receipt R3 --out ../recount
```

按文件登记的方案缺少任何一份执行清单或内容不一致时，复核会中止。`execution.status=matched` 表示清单与预登记和接收记录相符。早期回调方案可以在没有清单的情况下重算，标记为 `execution.status=not_supplied`，两类结果分列。程序身份、模型、实际提示和团队独立性仍需另行核实。

按[回执清单](../benchmarks/replication/REVIEW.md)操作。把 `receipt.template.json` 复制为 `receipt.json`，将 `state` 改为 `submitted` 并补全其余字段。通过私密渠道交回该文件以及 `REPORT.md`、`evidence.json` 和 `differences.json`。记录所有差异。L2 另附两份新档案和脱敏后的采集日志。L3 安排授权查验盲测材料。复核人确认团队独立性、文件摘要和证据来源后再统计团队数。公开赛道提交、同一团队运行三次或练习报告都不能证明已完成三队独立复现。

## 真人试验

每人完成两对匹配任务，每对分别在有、无助手的条件下做决策。只有协调人接收 `DaymarkBench-Human-Pilot.zip`。核对发布时的摘要，打开 `START.html`。在 `pilot.py` 所在目录运行[试验工具包](../benchmarks/fieldkit/README.zh-CN.md)。

```console
python pilot.py check
python pilot.py prepare --practice --out ../pilot-practice
python pilot.py inspect ../pilot-practice --practice
```

演练全程使用 `--practice`。正式试验前完成试验点审查和知情同意安排，确定获准使用的助手，约定退出、留存和报告规则。招募前用 `host/plan.html` 导出并固定 `../private/plan.json`。每个分组区块分配四个名额。

```console
python pilot.py prepare --plan ../private/plan.json --out ../private/pilot
```

在发放题本前，把 `prepare` 输出中 `--roster-sha256` 后的 64 个字符单独留存并注明日期。将后续示例中的 `HASH` 换成这个原始值，同时保留原方案文件。摘要遗失时暂停发放和计分，请勿用 ZIP 校验值或现有名单文件重新算出的值替代。

```console
python pilot.py inspect ../private/pilot --plan ../private/plan.json --roster-sha256 HASH
```

核对题本后，每位参与者只收到自己被分配的任务页、参与者说明和试验点信息。身份对照表另行保管。每个名额的回传文件各收一份，存入 `../private/pilot/results/`。缺失或撤回记录时停止报告整组结果。尊重退出意愿，所有原始材料均保密。

```console
python pilot.py blind ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --out ../private/review.html
```

盲评页面默认使用方案语言。可在 `blind` 命令中加 `--lang en` 或 `--lang zh` 指定语言。独立评审人只收到本次生成的盲评页面、评审说明和交回方式。不要提供分组、时间、身份或自动评分结果。将评审人导出的文件保存为 `../private/votes.json`。答案如有修订，需重新盲评。

```console
python pilot.py analyze ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --review ../private/votes.json --out ../private/summary.json
python pilot.py verify ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --review ../private/votes.json --summary ../private/summary.json
```

按原分配分析，包括分配到助理组但实际没有使用的情况。同时报告投入、纠正次数和质量。只有报告范围内的每次交付都合格，才计算净省时。惩罚后的预算差或联系次数本身无法证明节省了时间。

即使全部通过，也请检查 `interpretation.status`。少于 8 人、无法计算区间或净省时的 95% 区间下界不大于零时，不能据此宣称省时。`review_site_criteria` 表示还要对照原方案核查最小实际差异、质量与风险门槛及试验偏差。区间只反映固定题本下的人员差异。仅发布获得同意并通过披露审查的汇总数字。四题试测覆盖单次会话，后续回访需要另订方案并取得同意。
