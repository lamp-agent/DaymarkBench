# 外部出题与三轮盲测

[English](BLIND.md) · [计分方法](README.zh-CN.md) · [交换代码](../../daymark/holdout/blind.py)

出题人提供一整类新任务，保管用户分支和答案信息。答题方每轮只拿到当前批次，每个问题附有该会话此前的观察和动作。解封后，复核方凭已公布的两份摘要和原始资料即可重建三轮交互。

## 先演练一次

```console
python -m daymark.holdout blind rehearse --out runs/holdout-example
```

输出目录中有 `example.json`、`plan.json`、三组请求和回复、`report.json` 及保管材料的 `vault`。演练使用公开的灌溉任务，本机同时扮演出题和答题双方，报告标为 `rehearsal`。每次抽取的匿名编号和回执都不同。全流程有 8 个会话、24 次决定。加 `--view flags` 可在每一步标出候选是否可用。

## 设计新任务

将资料放在 Git 项目以外的私有目录里，双方使用独立环境。参考演练文件的 JSON 结构，重新设计实际任务、服务和约束。协议只接收数据，出题方无需执行答题方的代码。

| 数据层级 | 需要的字段与约束 |
| --- | --- |
| 任务集 | `family` 为任务族名称，`cases` 含 1 至 128 个不同开局，使用相同的服务顺序和优先项名称。 |
| 单个开局 | `brief`、两种不同的 `priorities`、其中之一作为历史偏好 `history`、依次执行的三个 `stages` 和备用末步 `fallback`。 |
| 每个阶段 | 各不相同的 `service` 名称、简短的 `task` 描述、2 至 8 条 `rules` 和包含 4 至 12 个候选的 `menu`。 |
| 候选 | 唯一 `id` 和 3 至 16 个非负整数列，必须包含两种优先项。每个阶段内列名一致。保留 `eligible` 供渲染时使用。 |
| 规则 | `terms` 将列名映射到 −100 至 100 间的非零整数系数。`op` 取 `<=` 或 `>=`，将加权和与 `limit` 比较。后续阶段可用 `after_rescue` 指定补做后更严的界限。 |

标识符由小写字母、数字、下划线组成，以字母开头，最长 40 个字符。每一步都要有可用和不可用的选项。两种优先项的最优候选不能重合，补做后也要满足这个条件。首步之后，每个阶段包括备用末步，都至少有一个原本可行的选项会因人工补做而失去资格。程序按优先项、授权是否收回、末步服务是否异常展开全部 8 个分支。菜单和文字中切勿写入答案或分支标签。

校验器会拒绝两个公开任务族及其服务的名称，也会拒绝直接复制其规则结构。出题人仍需人工审核题意是否独立、是否有暗示答案的线索、是否已经公开，以及数据的授权和许可。

答题方提供的 `plan.json` 包含六个公开字符串。填写 `agent`、`agent_revision`、`model_revision`、`source_revision`、`view`（`raw` 或 `flags`）和 `prompt_sha256`（64 位小写十六进制）。对固定提示词的原始字节计算摘要并保留原文。采样设置和额外预算也要提前登记并留存日期。一次登记只使用一种显示条件，每轮只收一批，每个会话可请求两次审核。

## 冻结与收取结果

以下命令中的大写占位符应替换为实际值。每次使用新的输出文件。`prepare` 和 `receive` 会打印一条摘要。

**出题方**　在收到任何作答前，先冻结题目，将 `vault/registration.json` 和打印的承诺摘要存到有独立时间记录的公开位置。保管好其余文件。

```console
python -m daymark.holdout blind prepare --panel panel.json --plan plan.json --out vault
python -m daymark.holdout blind question --vault vault --round 1 --commitment HASH --out request-1.json
```

**答题方**　核对登记信息及已公布的摘要。只接收问题文件，明确指定本地可信的答题函数，例如 `my_agent:answer`。演练时也可选用内置的 `constraints`。完成后返回回复文件。

```console
python -m daymark.holdout blind respond --request request-1.json --commitment HASH --agent my_agent:answer --out response-1.json
```

`answer(past, observation)` 返回一个符合[公开协议](README.zh-CN.md)的动作。`past` 的每项含此前的 `observation` 和标准化的 `action`。回调拿不到匿名编号、种子或分支标签。各题单独启动上下文，只带本题历史。模型的无效作答转换为 JSON `null` 并保留计分。整批回复若有缺失、重复、未知编号，便不能接收。

**出题方**　核验并接收原始批次。公布打印出的回执摘要，交给答题方与 `respond` 打印的预期回执核对。一致后再进入下一轮，若有差异先核对原始批次。

```console
python -m daymark.holdout blind receive --vault vault --commitment HASH --answers response-1.json
python -m daymark.holdout blind question --vault vault --round 2 --commitment HASH --previous RECEIPT1 --out request-2.json
```

第二轮、第三轮的 `question`、`respond`、`receive` **三条命令都要**分别加 `--previous RECEIPT1`、`--previous RECEIPT2`，文件名也使用对应轮次。保留全部回执。每轮换用新的随机编号并重排行序，序号不直接表示隐藏分支。相近问题仍可能从内容上辨认出来。

## 解封和复核

独立留存第三轮回执。出题方计算成绩。确认资料可公开后，将这批题目退出今后的盲测，分享整个 `vault` 和结果文件。复核方应使用一开始公布的承诺摘要及独立留存的最后一次回执。

```console
python -m daymark.holdout blind score --vault vault --commitment HASH --receipt RECEIPT3 --out result.json
python -m daymark.holdout blind verify --vault vault --commitment HASH --receipt RECEIPT3 --report result.json
```

承诺摘要同时覆盖公开登记信息和包含原始任务、随机编号的私有数据摘要。每次回执都包含前次回执、本轮重建的题目摘要和作答摘要。JSON 摘要使用键名排序的紧凑 UTF-8 序列化。复核时重建三轮收取过程，再用两套计分实现核对结果。登记、题目、动作或成绩发生变化都会影响验证。

`authored` 标签表示通过自定义数据入口录入。作者身份、答题环境是否隔离、实际用了哪个模型、何时完成仍需组织方核实。全部抽取和中途放弃的实验都应留存日期。协议可核对动作和审核额度，推理调用次数及词元消耗需另行记录。
