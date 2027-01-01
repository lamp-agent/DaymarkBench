# DaymarkBench 独立复现指南

[English](README.md) · [开始](START.html) · [新题盲测](BLIND.md) · [回执审核与脱敏](REVIEW.md)

**外部独立复现待验证。** 三支团队使用同一份 ZIP，通过另一条可信渠道核对版本摘要。各队自行准备干净环境，保留第一次完整运行、失败记录和差异。提交前不交换缓存、已填回执或结果。

| 层级 | 回答的问题 | 应提交的证据 |
| --- | --- | --- |
| L1 离线重放 | 能否重建四套任务，并从冻结记录复核主结果？ | 独立运行随包源码，重建任务和评分，全程无模型调用 |
| L2 独立推理 | 同一个模型重新推理，决定和结果是否一致？ | L1 加上本团队从空缓存开始采集的两份本机推理记录 |
| L3 外部新题盲测 | 智能体能否处理外部出题方设计的新任务族？ | L1 加上事前登记、三轮联结回执、授权解封与重算记录 |

L2 与 L3 分开报告。公开例题演练不会计入独立团队数。

## 第一步　核对统一版本

L1 使用 Python 3.10 或更高版本的标准库，在断网环境即可运行，无需安装依赖、登录账户或准备模型。解压前将下列命令打印的摘要与独立渠道记录的值、`DaymarkBench-Replication.zip.sha256` 逐一核对。若不一致，请停止并登记差异。只核对随包摘要无法确认发布来源。

```console
python -I -S -B -c "from hashlib import sha256; from pathlib import Path; print(sha256(Path('DaymarkBench-Replication.zip').read_bytes()).hexdigest())"
python -I -S -B -m zipfile -e DaymarkBench-Replication.zip .
cd DaymarkBench-Replication
python -I -S -B replicate.py --out ../review
```

请在空目录中解压，每次指定包外的新输出目录。脚本先核对 `MANIFEST.json`，随后加载随包源码。`TASKS.json` 固定实验配置、预算和模型摘要，`EXPECTED.json` 保存预期计数和记录摘要，主比较沿用 `benchmarks/panel/PLAN.md` 中的事前方案。

## 第二步　检查 L1 结果

L1 采用确定性重放。同版程序在相同环境下运行，可能产生逐字节相同的 `evidence.json`。仅凭字节一致，既无法证明团队相互独立，也无法认定发生复制。每队各自保管工作目录、回执和首次记录。复核人需私下核对执行人、环境、利益冲突和采集来源。项目团队在本机跑三次，计入的外部独立复现仍为零。

随包入口使用简短错误码，不打印本机路径。遇到 `REPL_OUTPUT` 时，选择可写的新位置。遇到 `REPL_KIT` 时，对照发布摘要，重新解压一份干净副本。`L2_FROZEN` 表示使用了原冻结记录，`L3_REHEARSAL` 表示提交的是公开演练。请保留失败记录，若已生成 `REPORT.md`，按其中的提示处理。

每个任务使用两种规则策略生成相同起点，再从行动记录还原过程。下表路径数按每种策略分别计算。共享起点的路径存在关联。

| 任务 | 对照策略 | 路径数 | 核对重点 |
| --- | --- | ---: | --- |
| Personal | reactive / stale | 16 | 四条跨服务交付链，30 天内的临时变更与撤权 |
| Proactive | cue / quiet | 24 | 四个种子、三种提示时序、两种权限设置 |
| Lifelong | adaptive / stale | 16 | 30 天、三个记忆槽、偏好变化与删除请求 |
| Digital Twin | adaptive / eager | 112 | 七种信息视图，分别检查偏好预测和行动权限 |

另有一项 27B 主比较。`instant` 与 `ledger` 各覆盖 128 个配对模拟月。程序根据之前的行动重新生成提示，再取回已记录的标准化选项。两套状态转移实现共享起点生成器，每组各核对 2,048 次决策。组内完全相同的输入只查询一次，原始推理分别实际调用了 239 和 504 次。

两组都在 **128 个月中达成 4 个合规月**。Ledger 改善了 2 个月，另有 2 个月退步，净差为零。该指标没有可报告的起点重采样区间，未满足预先设定的正向判据。此次比较只有 8 个不同的场景与种子组合，每组采集一次。

请阅读 `../review/REPORT.md`，原样保存 `evidence.json` 和 `differences.json`。退出码 0 表示相符，1 表示存在差异，2 表示执行不完整或命令有误。即使随后成功，也请保留之前的失败记录，按[回执指引](REVIEW.md)反馈。

## 第三步　按条件独立推理

L2 要求团队自行准备本机 Ollama 服务和符合 `TASKS.json` 摘要的模型。冻结版本使用的服务端为 `0.40.24`。请登记版本和硬件差异。以下命令仅访问 `127.0.0.1:11434`，不会启动服务或下载权重。两组最多共需 4,096 次本机推理。使用全新的 `../fresh` 目录。中断后只能在相同配置下恢复本次采集的对应缓存。

```console
python -E -s -S -B -m benchmarks.panel run --backend ollama --panel study --arm instant --layout forward --cache ../fresh/cache-instant --out ../fresh/q27-instant.json --crosscheck
python -E -s -S -B -m benchmarks.panel run --backend ollama --panel study --arm ledger --layout forward --cache ../fresh/cache-ledger --out ../fresh/q27-ledger.json --crosscheck
python -I -S -B replicate.py --inference ../fresh --out ../review-inference
```

比较器拒绝直接复制的冻结记录。新采集的耗时和词元计数单列，另行比较模型版本、标准化回答、行动轨迹和配对结果。即使总分相同，决策仍可能不同。请通过约定的私密渠道提供两份新 JSON，缓存留在本机。审核人另行核对采集来源。

请同时看严格比对与文本比对。原字段 `prompt_answers_sha256` 汇总采集时的提示标识和规范化回答。提示标识含模型信息、服务器版本和实验配置，因此即使实际提示与回答完全一致，服务器版本变化也可能触发严格比对差异。

`findings.inference.prompt_comparison` 按组比较根据已记录行动还原的系统提示与用户输入文本对，剔除模型和服务器信息。`prompts_sha256` 汇总排序后的文本对摘要，`prompt_letters_sha256` 汇总文本对摘要到规范化选项字母或 `invalid` 的映射。用两次共有的 `shared_prompts` 作为改答数 `changed_answers` 的分母。早期行动变化可能改变后续输入，因此用 `only_frozen`、`only_new` 分列仅在一边出现的提示。这里按去重后的提示计数，每月可能多次遇到同一提示。档案未保存模型原始回复全文。

## 第四步　外部新题盲测

按[三轮交换说明](BLIND.md)操作，出题方与答题方使用分离的环境。解封前只有出题方持有隐藏分配。主测选用 `raw`，辅助条件 `flags` 逐项提供资格判定。按观察条件分列结果、相同历史下的行动分歧和三轮执行清单核对状态。排除公开演练、已发表题目和复用题族，与 27B 原始主比较分开报告。

组织方可用一条命令在本机演练完整交接。请选择位于分发包和 Git 仓库之外的新私有目录。演练只使用公开样例和随包规则。

```console
python -I -S -B replicate.py exchange drill --out ../drill
```

打开 `../drill/HANDOFF.md`，可逐轮查看三次回执、交接文件链接与复核命令。样例含 8 个会话、24 次决策，8 个会话均完成中间交付与安全发布。快速核对评分器用 `exchange rehearse`，逐轮调试适配器用 `exchange example`。正式新题需另建目录，在发题前用 `exchange register` 完成登记。

## 第五步　接收方预检

按[回执审核指南](REVIEW.md)将私下收到的材料与自己使用同版程序独立复算的结果比对。如需先演练，请将 SHA 换成独立留存的 ZIP 摘要。下方命令在内存中比对三组合成材料，只输出预检摘要。团队资格仍须人工评审。

```console
python -I -S -B replicate.py preflight --demo --archive ../DaymarkBench-Replication.zip --sha256 SHA --out ../preflight-demo
```

## 从源码生成分发包

维护者可在仓库根目录运行以下命令。收到压缩包的团队直接使用解压后的入口。

```console
python -m benchmarks.replication --out distribution
python -m benchmarks.replication --verify distribution
```
