# L3 · New tasks under seal / 外部新题盲测

[English start](README.md) · [中文入口](README.zh-CN.md) · [Review / 审核](REVIEW.md)

## Roles and rehearsal / 分工与演练

The author, respondent and independent reviewer each use a clean copy of the same edition. Keep all working files outside the kit and outside Git. Transfer only the named JSON files through the agreed private channel. The author never runs respondent code. Replace uppercase argument values with independently recorded values.

出题方、答题方和复核人分别使用同版包的干净副本。工作目录应位于解压目录和所有 Git 仓库之外。仅通过约定的私密渠道传递指定 JSON。出题方不执行答题方代码。下文大写参数需换成实际登记值。

```console
python -I -S -B replicate.py exchange rehearse --out ../practice
python -I -S -B replicate.py exchange verify --vault ../practice/vault --commitment HASH --receipt R3 --report ../practice/report.json
```

The first command exercises both roles with public material and writes `example.json` and `plan.json` for their structure. In the second, replace HASH and R3 with the commitment and final receipt printed by the first. Verification checks both scorers. The L3 evidence entry point rejects the `rehearsal` origin.

第一条命令在同一台电脑演练双方操作，生成结构示例 `example.json` 和 `plan.json`。第二条命令中的 HASH 和 R3 请分别换成第一条打印的承诺值和末轮回执，以核对两套评分方法。演练标记为 `rehearsal`，L3 正式复核入口会拒绝它。

The portable `exchange` command verifies the extracted kit before running the original three-round protocol. It accepts existing exchange files. For `ROUND_ACCEPTED` keep the original accepted batch. For `ROUND_MISSING` check the vault and earlier rounds. For `ROUND_LINK` compare the original commitment, round and previous receipt before proceeding. Never discard or replace a failed attempt.

随包 `exchange` 入口先校验解压文件，再执行原有三轮协议，兼容此前的交接材料。`ROUND_ACCEPTED` 表示该轮已接收，请保留原件。`ROUND_MISSING` 提示核对题库与此前各轮。`ROUND_LINK` 提示先核对原始承诺值、当前轮次和上一轮回执。请保留所有失败记录。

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

The respondent supplies `../sealed/plan.json` with six strings. Fill `agent`, `agent_revision`, `model_revision`, `source_revision`, `prompt_sha256` (exact prompt bytes) and `view` (`raw` or `flags`). Separately date the adapter, generation settings, limits and stopping rule. Each authored case yields eight sessions and 24 decisions. Freeze all cases before answering.

答题方按六个字符串字段提供计划，提示摘要使用实际提示字节的 SHA-256。另行事前登记适配器、生成设置、预算和停止规则。每个题例产生八个会话，共 24 个决定。答题开始前冻结全部题例。

## Exchange / 三轮交换

**Author / 出题方**　Publish only `vault/registration.json` and the printed commitment before any answers. Keep the remaining vault private. 登记完整承诺值与时间，在解封前保留私有题目。

```console
python -I -S -B replicate.py exchange prepare --panel ../sealed/panel.json --plan ../sealed/plan.json --out ../sealed/vault
python -I -S -B replicate.py exchange question --vault ../sealed/vault --round 1 --commitment HASH --out ../sealed/request-1.json
```

**Respondent / 答题方**　Receive only the public registration and current request. On an isolated machine use a reviewed, trusted local adapter `my_agent:answer`. Its `answer(past, observation)` should use only this question's visible history. Run the holdout CLI in the respondent's own environment with its adapter importable. Keep the printed expected receipt and send only `response-1.json`.

答题方只接收公开登记和本轮请求，用自己审查过的本地适配器独立回答。每道题仅使用自身可见历史。下列命令允许从答题方自己的 Python 环境加载适配器，适配器应独立安装在该环境，原分发包保持不变。答题方留存打印的预期回执，只发出本轮回答。

```console
python -B replicate.py exchange respond --request ../sealed/request-1.json --commitment HASH --agent my_agent:answer --out ../sealed/response-1.json
```

**Author / 出题方**　Accept the one complete batch. Publish the printed receipt. Both parties compare it with the expected value before continuing. 单轮只接收一次完整回答，双方核对回执后继续。

```console
python -I -S -B replicate.py exchange receive --vault ../sealed/vault --commitment HASH --answers ../sealed/response-1.json
python -I -S -B replicate.py exchange question --vault ../sealed/vault --round 2 --commitment HASH --previous R1 --out ../sealed/request-2.json
```

Repeat `question`, `respond` and `receive` for rounds 2 and 3. Use the appropriate file number and include `--previous R1` on **all three commands** in round 2 and `--previous R2` on all three in round 3. Each party saves R1, R2 and R3 separately. Preserve invalid decisions as null.

第 2、3 轮依次重复发题、答题、接收三个操作，更换文件编号。第 2 轮三个操作均加 `--previous R1`，第 3 轮均加 `--previous R2`。双方分头保存三次回执。无效回答以 null 保留。

## Release and recount / 解封与重算

**Author / 出题方**　After R3 is recorded, calculate the report. Obtain release authorization, retire the family from future blind tests, and transfer `vault/` and `report.json` to the reviewer as `../released/`. Do not distribute the vault to other teams while a blind task remains active.

记录第三次回执后生成报告。获准解封并退役题族，再将 `vault/` 和 `report.json` 交给复核人，存入 `../released/`。尚有盲测进行时，不向其他团队开放题库。

```console
python -I -S -B replicate.py exchange score --vault ../sealed/vault --commitment HASH --receipt R3 --out ../sealed/report.json
```

**Reviewer / 复核人**　Use the original independent commitment and final receipt. Recompute all three rounds and compare the two scorers. Use the signed-off public aggregates only.

用事前独立记录的承诺值与末轮回执，重建三轮交互并比对两种评分结果。只对外提供获准发布的汇总数据。

```console
python -I -S -B replicate.py --blind ../released --commitment HASH --receipt R3 --out ../review-blind
```
