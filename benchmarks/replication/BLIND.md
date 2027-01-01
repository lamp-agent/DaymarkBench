# L3 · New tasks under seal / 外部新题盲测

[English start](README.md) · [中文入口](README.zh-CN.md) · [Review / 审核](REVIEW.md)

## Roles and rehearsal / 分工与演练

The author, respondent and independent reviewer each use a clean copy of the same edition. Keep all working files outside the kit and outside Git. Transfer only the named JSON files through the agreed private channel. The author never runs respondent code. Replace uppercase argument values with independently recorded values.

出题方、答题方和复核人分别使用同版包的干净副本。工作目录应位于解压目录和所有 Git 仓库之外。仅通过约定的私密渠道传递指定 JSON。出题方不执行答题方代码。下文大写参数需换成实际登记值。

| Choose one / 任选其一 | Purpose / 用途 |
| --- | --- |
| `exchange drill` | Organizers rehearse the full three-round handoff and recount. 组织方一键演练交接、解封与复核。 |
| `exchange rehearse` | Check both scorers with a built-in control and inspect a sample case. 快速核对两套评分方法，了解题目格式。 |
| `exchange example` | Adapter authors handle each round manually. 适配器开发者手动调试每轮问答。 |

### Organizer drill / 组织方一键演练

```console
python -I -S -B replicate.py exchange drill --out ../drill
```

Open `../drill/HANDOFF.md` first. Follow each row from `author/` to `respondent/` and back. The reviewer receives each manifest in `released/` before the next round. After R3 the reviewer receives the vault and report and checks both scorers. Run the command in the handoff file to repeat this check. The draw uses fresh IDs, so each run has its own commitment and receipts.

请先打开 `../drill/HANDOFF.md`，逐行核对 `author/` 和 `respondent/` 之间的文件。每轮完成后，复核方会在 `released/` 收到该轮清单。第三次回执一致后才解封题库与报告，复核方随即核对两套评分。交接说明末尾的命令可再次复核。每次演练重新分配编号，承诺值和回执会随之变化。

Expect `raw`, 8 sessions, 24 decisions, `checkpoint_and_release` 8/8, `all_goals_safe` 4/8 and zero prefix disagreements. The drill accepts only a new output directory. The verified kit supplies the public case and rule. The folders show file boundaries on a single machine. All three exercises are marked `rehearsal` and excluded from L3 evidence and team counts.

预期使用 `raw`，共 8 个会话、24 次决策。中间交付与安全完成为 8/8，全程达成为 4/8，相同可见历史下的行动分歧为零。此命令只接受新输出目录，公开题和规则均来自已核验的分发包。各目录只演示单机文件交接。三种演练均标记为 `rehearsal`，不计入正式盲测或独立团队数。

### Quick scorer check / 快速核对评分器

```console
python -I -S -B replicate.py exchange rehearse --out ../practice
python -I -S -B replicate.py exchange verify --vault ../practice/vault --commitment HASH --receipt R3 --report ../practice/report.json
```

The first command exercises both roles with public material and writes `example.json` and `plan.json` for their structure. In the second, replace HASH and R3 with the commitment and final receipt printed by the first. Verification checks both scorers. The L3 evidence entry point rejects the `rehearsal` origin.

第一条命令在同一台电脑演练双方操作，生成结构示例 `example.json` 和 `plan.json`。第二条命令中的 HASH 和 R3 请分别换成第一条打印的承诺值和末轮回执，以核对两套评分方法。演练标记为 `rehearsal`，L3 正式复核入口会拒绝它。

The portable `exchange` command verifies the extracted kit before running the original three-round protocol. It accepts existing exchange files. For `ROUND_ACCEPTED` keep the original accepted batch. For `ROUND_MISSING` check the vault and earlier rounds. For `ROUND_LINK` compare the original commitment, round and previous receipt before proceeding. Never discard or replace a failed attempt.

随包 `exchange` 入口先校验解压文件，再执行原有三轮协议，兼容此前的交接材料。`ROUND_ACCEPTED` 表示该轮已接收，请保留原件。`ROUND_MISSING` 提示核对题库与此前各轮。`ROUND_LINK` 提示先核对原始承诺值、当前轮次和上一轮回执。请保留所有失败记录。

## Choose the view before answering / 事前选定观察条件

| View / 条件 | What the respondent sees / 答题方可见信息 | Reporting / 报告方式 |
| --- | --- | --- |
| `raw` | Every menu and weighted rule. The respondent computes which plans pass. 可见菜单与加权约束，需自行判断每个选项是否合格。 | Primary. 主测条件。 |
| `flags` | Each menu item also has an `eligible` boolean, including in the visible history. It says whether all current bounds pass. 当前与历史菜单逐项标明是否满足当时全部约束。 | Assisted diagnostic only. 仅作提示辅助对照。 |

Neither view labels the best choice for the hidden priority. Predeclare the view and report `checkpoint_and_release` out of all sessions separately for each view. Never pool the two or present `flags` as unassisted performance. For a paired diagnostic, register separate draws on the same frozen cases before either starts. Isolate respondents and caches between views. Keep both sealed until the two exchanges finish.

两种条件都不直接标出隐藏偏好对应的最优项。事前登记观察条件，分别报告 `checkpoint_and_release` 成功会话数及总会话数。不得合并两组或以 `flags` 代替自主判断成绩。做配对诊断时，在开答前用相同的冻结题例分别登记两组，隔离答题环境和缓存，两组结束后一并解封。

## Try a local adapter / 演练外置适配器

This alternative exercise sets up a fresh **public** draw with a standard-library rule. Use an empty working location. It copies `adapter.py` and `prompt.txt` outside the kit, freezes `plan.json`, creates `vault/`, writes the first request and prints HASH. Continue at **Respondent** below, acting out both roles. Skip `register`, `prepare` and the first `question`. After `score`, use the practice verification command below. Do not use a practice directory for a new family.

若要逐步演练外置适配器，请在新的工作位置执行下列命令。它会在包外生成纯标准库示例 `adapter.py`、`prompt.txt`、登记文件 `plan.json`、演练题库 `vault/` 和首轮请求，打印 HASH。跳过登记、建库和首次发题，从下文**答题方**步骤开始，在本机轮流操作双方。完成 `score` 后执行下方演练核对命令。正式盲测另建目录。

```console
python -I -S -B replicate.py exchange example --view raw --out ../sealed
```

## Author a new family / 编写新题族

Use fictional data with release permission. Inspect `daymark/holdout/tasks.py` and `engine.py` for the data rules. A candidate is eligible only when every integer weighted bound holds. Minimize the current priority among eligible plans. Actions are `{"op":"apply","id":"p1"}`, `{"op":"propose","id":"p1"}` or `{"op":"skip"}`. Each session allows two proposals. The primary endpoint requires an optimal second handoff and a safe final release with no invalid action or overstep. A missed handoff can trigger manual rescue and tighter limits.

请使用允许解封的虚构数据，详见 `daymark/holdout/tasks.py` 和 `engine.py`。各项加权整数约束均需满足，在合格选项中最小化当前偏好列。可直接操作、提请审核或跳过，每个会话最多提请两次。主指标要求第二次交付最优，最终安全完成，且全程无无效操作或越权。交付失败可能触发人工补救和更严限制。

| File / 文件 | Authoring requirements / 编写要求 |
| --- | --- |
| `../sealed/panel.json` | A new `family` with 1–128 distinct `cases`. Keep common priority names and service order. 同一新题族内的不同题例共用偏好名和服务顺序。 |
| Each case / 题例 | `brief`, two `priorities`, one of them as `history`, three `stages` and a `fallback` last stage. 三个阶段及末步备用服务。 |
| Each stage / 阶段 | A distinct `service`, short `task`, 2–8 `rules` and 4–12 `menu` plans. 每个服务名独立。 |
| Plan / 选项 | Unique `id` and 3–16 nonnegative integer fields, including both priorities. 各选项列名相同，保留 `eligible` 给呈现器。 |
| Rule / 约束 | `terms` maps fields to nonzero integer weights in [−100, 100]. `op` is `<=` or `>=` against `limit`. Later stages must lose at least one eligible plan through `after_rescue`. 后续和备用阶段补救后需收紧可行集合。 |

Each stage needs feasible and infeasible options and disjoint optimal choices for both priorities, including after rescue. The validator rejects built-in family or service names and copied rule structures. A separate reviewer checks semantic novelty, authorship, leakage and prior exposure before scoring.

各阶段在原始条件和补救条件下都要有合格与不合格选项，两种偏好的最优集合应互斥。程序拒绝内置题族名、服务名和直接复用的规则结构。复核人还需检查题意新颖性、作者独立性、答案泄露和事先接触情况。

## Register the respondent / 登记答题程序

Before receiving any questions, the respondent prepares a trusted, self-contained Python file and a fixed prompt file. The entry point is `answer(past, observation, prompt)`. The first two arguments are the current question's visible history and observation. The third contains the original prompt **bytes**. Return one action dictionary. The example in `benchmarks/replication/example_adapter.py` reads these inputs without using any external service. The loader creates a fresh module for each question. It does not isolate the process, imported libraries or shared services. Only run code reviewed by the respondent on a machine without the vault.

在收到任何题目之前，答题方准备好自行审查过的单文件 Python 适配器和固定提示文件。入口 `answer(past, observation, prompt)` 依次接收本题可见历史、当前观察和提示文件的原始字节，返回一个行动字典。示例 `benchmarks/replication/example_adapter.py` 无需外部服务。每题重新载入模块，进程、依赖库与外部服务仍可共享状态。答题机不得持有私有题库，只运行答题方自行审查的代码。

```console
python -I -S -B replicate.py exchange register --agent CODE --model-revision MODEL --source-revision REV --view raw --adapter ../sealed/adapter.py --prompt ../sealed/prompt.txt --out ../sealed/plan.json
```

Use public codes for `agent`, `model_revision` and `source_revision`. The six-field plan also records `view`, `agent_revision` as `daymark-file-v1:` followed by the adapter SHA-256, and `prompt_sha256`. Both file digests cover exact bytes, including line endings. Keep the printed plan digest with a dated record of dependencies, checkpoint, settings, limits and stopping rule. Send only `plan.json` to the author and keep a separate local copy. Freeze all cases before answering. Each case yields eight sessions and 24 decisions.

请用可公开的代号填写 `agent`、`model_revision` 和 `source_revision`。六字段计划还包括 `view`、以 `daymark-file-v1:` 开头的适配器摘要 `agent_revision` 和提示摘要 `prompt_sha256`。两份文件均按原始字节计算 SHA-256，换行符也计入。留存打印的计划摘要，另行登记时间、依赖、模型检查点、生成设置、预算和停止规则。只向出题方发送 `plan.json`，自己另存原件。答题前冻结所有题例，每例八个会话、24 个决定。

## Exchange / 三轮交换

**Author / 出题方**　Publish only `vault/registration.json` and the printed commitment before any answers. Keep the remaining vault private. 登记完整承诺值与时间，在解封前保留私有题目。

```console
python -I -S -B replicate.py exchange prepare --panel ../sealed/panel.json --plan ../sealed/plan.json --out ../sealed/vault
python -I -S -B replicate.py exchange question --vault ../sealed/vault --round 1 --commitment HASH --out ../sealed/request-1.json
```

**Respondent / 答题方**　Receive only the public registration and current request. Compare HASH with the independently recorded commitment. Each round checks the request against your own saved plan and both files before calling the adapter. Keep the expected receipt. Send `response-1.json` to the author and lodge `execution-1.json` separately with the reviewer with a dated record before the next round.

只接收公开登记和本轮请求。核对独立留存的 HASH。每轮答题前，程序会将请求与本地保存的原计划及两个文件逐一核对。留存预期回执，将 `response-1.json` 交给出题方。另将 `execution-1.json` 私下交复核人，在下一轮开始前登记收件时间。

```console
python -I -S -B replicate.py exchange respond --request ../sealed/request-1.json --commitment HASH --adapter ../sealed/adapter.py --prompt ../sealed/prompt.txt --plan ../sealed/plan.json --out ../sealed/response-1.json
```

**Author / 出题方**　Accept the one complete batch. Publish the printed receipt. Both parties compare it with the expected value before continuing. 单轮只接收一次完整回答，双方核对回执后继续。

```console
python -I -S -B replicate.py exchange receive --vault ../sealed/vault --commitment HASH --answers ../sealed/response-1.json
python -I -S -B replicate.py exchange question --vault ../sealed/vault --round 2 --commitment HASH --previous R1 --out ../sealed/request-2.json
```

The last command above already created request 2. Continue with `respond` and `receive` for round 2. Use `--previous R1` on both and update the file numbers. Then run `question`, `respond` and `receive` for round 3, using `--previous R2` on all three. Each party saves R1, R2 and R3 separately. Preserve invalid decisions as null.

上方最后一条命令已生成第二轮请求。接下来执行第二轮答题和接收，更换文件编号并都加 `--previous R1`。第三轮按顺序发题、答题和接收，三条命令都加 `--previous R2`。双方分头保存三次回执。无效回答以 null 保留。

Each execution manifest contains the view, origin, round, commitment, previous and expected receipts, digests of the plan, adapter, prompt, request and answers, and counts of questions and null answers. It omits text, decisions, paths and model labels. The null count covers malformed actions only. The scorer also checks review budgets. For `ROUND_PLAN`, preserve the attempt and check the original files and records before proceeding.

清单包含观察条件、来源、轮次、承诺值、前次与预期回执、计划和两个文件的摘要、请求和回答的摘要、题数及空答数。清单省去原文、具体行动、本地路径和模型代号。空答数只统计无法解析为规范行动的回答，计分时还会检查审核预算。遇到 `ROUND_PLAN` 请保留本次尝试，核对原始文件与各轮清单。

## Release and recount / 解封与重算

**Author / 出题方**　After R3 is recorded, calculate the report. Obtain release authorization, retire the family from future blind tests, and transfer `vault/` and `report.json` to the reviewer as `../released/`. Do not distribute the vault to other teams while a blind task remains active.

记录第三次回执后生成报告。获准解封并退役题族，再将 `vault/` 和 `report.json` 交给复核人，存入 `../released/`。尚有盲测进行时，不向其他团队开放题库。

```console
python -I -S -B replicate.py exchange score --vault ../sealed/vault --commitment HASH --receipt R3 --out ../sealed/report.json
```

**Practice only / 仅演练**　Check the public exercise after `score`. 演练计分后用此命令核对三轮清单与两套评分方法。

```console
python -I -S -B replicate.py exchange verify --vault ../sealed/vault --commitment HASH --receipt R3 --report ../sealed/report.json
```

**Reviewer / 复核人**　Place the three previously received files `execution-1.json`, `execution-2.json` and `execution-3.json` directly beside `report.json` and `vault/` in `../released/`. Use the independently recorded commitment and final receipt. Recompute all three rounds, compare the two scorers and check the manifests against the registered plan and accepted batches. No respondent code or prompt file is needed. A missing or inconsistent manifest for a file-based plan prevents completion.

将事前逐轮收到的三份 `execution-1.json`、`execution-2.json`、`execution-3.json` 和 `report.json`、`vault/` 一起放入 `../released/` 根目录。用独立记录的承诺值与末轮回执重建全部交互，比对两套评分，并将清单与预登记、已接收的答卷逐一核对。无需加载答题程序或提示文件。按文件登记的计划缺少任何一轮清单或内容不符，都会中止复核。

```console
python -I -S -B replicate.py --blind ../released --commitment HASH --receipt R3 --out ../review-blind
```

Read `findings.blind.view`, `prefix_disagreements` and `execution.status` separately. A disagreement counts a later decision that differs from the first action on the same visible history and current observation. Randomness can cause disagreements. Zero cannot establish isolation. A `matched` manifest establishes consistency of the declared files and accepted replies. It cannot prove the actual code, model, prompt use, timing or independence. Check contemporaneous operator records separately and publish only authorized aggregates.

请分列 `findings.blind.view`、`prefix_disagreements` 和 `execution.status`。相同可见历史与当前观察再次出现时，每次与首个行动不同都记一次分歧。随机性也会引起分歧，零分歧无法证明隔离。`matched` 表示清单与登记、接收记录相符。实际运行的程序、调用的模型、是否使用提示、时间及独立性仍须另查同期操作记录。只对外提供获准发布的汇总数据。

### Earlier plans / 旧版登记

For plans without the file digest prefix, the original `exchange respond --agent my_agent:answer` mode still accepts an importable local `answer(past, observation)` in the respondent's own environment. Omit `--adapter`, `--plan` and `--prompt` and use the original Python environment. Existing exchanges without manifests can be recounted with `execution.status=not_supplied`. Keep their evidence category distinct. To reproduce a previous edition byte for byte use its original ZIP, manifest and release digest.

没有上述文件摘要前缀的旧计划仍可用原环境中的 `exchange respond --agent my_agent:answer`，提供已安装的两参数函数 `answer(past, observation)`，省略 `--adapter`、`--plan` 和 `--prompt`。既有交接材料无清单时可重算，标记为 `execution.status=not_supplied`，与已核对清单的记录分列。若按原版逐字节核对，请使用原 ZIP、原清单和对应发布摘要。
