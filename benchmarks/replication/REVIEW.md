# Returning evidence / 回执审核与脱敏

[English start](README.md) · [中文入口](README.zh-CN.md) · [Discrepancy form / 差异表](DISCREPANCY.template.md)

## Recipient / 复现方

1. Agree on a random team code and level with the coordinator before running. Keep a dated private record of the ZIP checksum retrieved independently of the package. Use a newly provisioned machine or isolated environment controlled by the recipient. No project authors operating the run, shared response caches, prior results passed as new outputs or copying another team's files.
2. Preserve all attempts. Copy `receipt.template.json` to `receipt.json` outside the kit. Set `state` to `submitted`. Supply the agreed code, an ISO 8601 UTC finish time, the ZIP SHA-256 and true/false answers for the remaining blank fields. Retain the prefilled digests. A template has no evidentiary status.
3. Submit `receipt.json`, `evidence.json`, `differences.json` and `REPORT.md` through the agreed private channel. Include a completed discrepancy form for any mismatch, runtime variation, interruption or procedural exception. For L2 attach only the two new normalized archives and a redacted acquisition log. For L3 follow the authorized transfer in [BLIND.md](BLIND.md).
4. Keep identifiable contacts and conflict details in a separate private channel. Never include account names, absolute paths, device serials, hostnames, tokens, credentials, private prompts, original user data or unreleased task content. If a file unexpectedly contains sensitive material, withhold it and agree on a reviewed replacement. Preserve the original privately.

1. 运行前与协调人约定随机团队代号和复现层级，另行留存带日期的 ZIP 摘要。团队自行准备独立环境。项目作者不参与代跑，团队之间不共享回答缓存，不把历史产物或他队文件当作本次输出。
2. 保留全部尝试。将 `receipt.template.json` 复制为包外的 `receipt.json`，把 `state` 改为 `submitted`，填写约定代号、ISO 8601 UTC 完成时间、ZIP 摘要和剩余布尔字段。保留预填的文件摘要。空白模板不能认定为有效回执。
3. 通过约定的私密渠道交回四份文件。出现差异、运行环境变更、中断或流程偏离时附上差异表。L2 另交两份新采集的标准化记录和脱敏运行日志，L3 按[盲测流程](BLIND.md)授权交接。
4. 真实联系人与利益冲突详情单独私下核实。材料中去除账号、绝对路径、设备序列号、主机名、令牌、凭据、私有提示、真实用户数据和未解封试题。如发现敏感信息，暂停传递该文件，协商脱敏版本，原件仅私下保留。

Use a random `team_code` of 1–64 ASCII letters, digits, underscores or hyphens starting with a letter or digit. Keep its mapping elsewhere. Write `finished_utc` as `YYYY-MM-DDTHH:MM:SSZ`. Enter JSON booleans `true` or `false` without quotes for all six declarations. Answer truthfully even when the answer rules out independent credit or publication. Keep edits confined to `receipt.json`. Attach any explanation separately.

请使用 1 至 64 位随机 `team_code`，以英文字母或数字开头，可含下划线和连字符，映射表另存。`finished_utc` 使用 `YYYY-MM-DDTHH:MM:SSZ`。六项声明请填写不带引号的 JSON 布尔值 `true` 或 `false`。即使不满足独立复现或公开条件也须如实填写。只编辑 `receipt.json`，情况说明另附。

## Try the offline check / 演练离线预检

Work from the verified, extracted kit. Replace SHA with the 64-character release digest you recorded independently. For every command choose a fresh private output folder outside the kit. This example checks the ZIP and its inventory, then compares three synthetic pairs in memory. It creates only `PREFLIGHT.md` and `preflight.json`. It neither runs tasks nor produces a team receipt.

进入已经核对并解压的分发包目录。将 SHA 替换为独立留存的 64 位发布摘要。每次在包外选择新的私有输出目录。演练先核对 ZIP 和文件清单，再在内存中比对三组合成材料。只写入 `PREFLIGHT.md` 和 `preflight.json`，不跑基准任务，也不生成团队回执。

```console
python -I -S -B replicate.py preflight --demo --archive ../DaymarkBench-Replication.zip --sha256 SHA --out ../preflight-demo
```

## Check a private return / 预检实际回传

1. Save the four returned files unchanged in `../returned/`. Obtain the original release ZIP and SHA independently of the submission. Do not use a ZIP, executable or replay folder supplied by the participant as the reviewer's trusted copy.
2. On your own clean copy of that edition, run **one** matching command below. Keep all four generated files in `../recomputed/`, including the untouched `receipt.template.json`. For L2 put the two submitted inference archives in `../fresh/`. For L3 follow [the authorized release procedure](BLIND.md) and replace HASH and R3 with the original commitment and final receipt. An exit of 1 from the replay means you should retain the differences and continue to preflight.
3. Run the check below with the agreed level. Replace L1 with L2 or L3 as appropriate. For an earlier edition without this command, use the original ZIP and original edition to recompute first, then run preflight in the newer trusted kit. Point the paths at the original ZIP, its recorded digest and the two original-edition folders. The checker reads archive files as data only.

1. 在 `../returned/` 中原样保存回传的四份文件。通过独立渠道取得对应原版 ZIP 和摘要。复核端使用自己核验过的副本。不要将参评方提供的程序、压缩包或复算目录直接用作复核依据。
2. 在自己的同版干净副本中，按实际层级**只选下方一条**命令复算。保留 `../recomputed/` 中全部四份文件，包括原样的 `receipt.template.json`。L2 将对方两份推理档案放在 `../fresh/`。L3 按[解封流程](BLIND.md)取得授权，用事前留存的承诺值和末轮回执替换 HASH、R3。复算退出码为 1 时保留差异，继续预检。
3. 按事前约定的层级运行预检，将示例中的 L1 换成对应的 L2 或 L3。早期版本若不含此命令，先用原 ZIP 和原版程序独立复算，再进入含此命令的可信新版包。参数仍指向原版 ZIP、原发布摘要与两份原版材料目录。预检只读取压缩包中的数据。

**Choose one replay / 选择一条复算命令**

```console
python -I -S -B replicate.py --out ../recomputed
python -I -S -B replicate.py --inference ../fresh --out ../recomputed
python -I -S -B replicate.py --blind ../released --commitment HASH --receipt R3 --out ../recomputed
```

**Compare / 比对**

```console
python -I -S -B replicate.py preflight --archive ../DaymarkBench-Replication.zip --sha256 SHA --level L1 --returned ../returned --recomputed ../recomputed --out ../preflight
```

The checker validates the submitted state, field types, level, original archive, manifest, file inventory and both pairs of evidence and difference digests. It compares full typed `findings`, the ordered differences including both values, and the original `REPORT.md`. It tracks whether the environments differ separately. Read the two preflight files locally. Keep the original private files and every failed attempt.

程序会检查已提交状态、字段类型、复现层级、原始 ZIP、清单、包内文件及两组证据与差异文件的摘要。随后逐项比对 `findings` 的类型和值、按顺序记录的差异及其预期值与实际值、原始 `REPORT.md`。环境是否变化单列。请在本地阅读两份预检摘要，原件和失败记录继续私下保存。

| Exit / 退出码 | Result / 结果 | Action / 处理 |
| --- | --- | --- |
| 0 | `checks_match` | Matching records and no reported differences. Continue human review. 材料一致，无记录差异，继续人工评审。 |
| 1 | `differences_reproduced` | Both runs reproduce the same differences. Keep them for review. 双方复现出相同差异，照实保留并审核。 |
| 2 | `incomplete` or usage error / 执行不完整或命令有误 | Check missing files, interrupted runs, level and options. Preserve the attempt. 检查缺件、中断、层级和参数，保留本次记录。 |
| 3 | `mismatch` | Resolve the indicated issue with the original files. Do not edit digests or remove differences. 回到原件排查所列问题，不改摘要、不删差异。 |

If one side stops early, `RETURN_INCOMPLETE` identifies the team's attempt and `RECOUNT_INCOMPLETE` identifies the reviewer's. Check that side's original report. A missing input or an interrupted run alone yields exit 2. A confirmed conflict in the available edition, hashes or shared findings takes priority and yields exit 3 even when some files are missing. Keep both records and use a new folder for any repeat.

一侧未完成时，`RETURN_INCOMPLETE` 表示团队回传不完整，`RECOUNT_INCOMPLETE` 表示接收方复算不完整。请先核对对应一侧的原始报告。仅有缺件或中断时退出码为 2。如果可核对的版次、摘要或双方已有结果存在明确冲突，优先按冲突处理，退出码为 3。保留双方原件，重试使用新目录。

`ARCHIVE` and `MANIFEST` refer to the edition. `RETURN_*` and `RECOUNT_*` distinguish the two folders. `SAME_INPUT` means an input was reused directly. `FINDINGS`, `DIFFERENCES` and `REPORT` identify the comparison to inspect privately. A successful `--demo` exits 0 with `mode=demo`. Every real return remains **pending human review**. Neither a matching record nor a checked declaration establishes independence, actual model execution or permission to publish.

`ARCHIVE`、`MANIFEST` 指向版次核验。`RETURN_*` 与 `RECOUNT_*` 分别指向回传目录与复算目录。`SAME_INPUT` 表示直接复用了同一输入。`FINDINGS`、`DIFFERENCES` 和 `REPORT` 指明应私下复查哪项比对。演练成功时退出码为 0，标记 `mode=demo`。所有实际回传均**待人工评审**。材料相符或声明格式正确，均无法证明团队独立、模型实际运行过或获得公开授权。

## Reviewer / 复核人

An L1 replay has no random run identifier. Two independent teams can produce byte-identical evidence in equivalent environments. Treat a repeated digest as a reason to check provenance, without accepting or excluding a team on that basis alone. Keep team mappings and private records separate.

L1 回放没有随机运行编号。同等运行环境下，两支独立团队可能生成逐字节一致的证据。摘要相同时请核对来源，不能仅凭摘要相同就认定或排除某支团队。分开保管团队代号映射和私下核实记录。

- Verify the team's identity privately, check for overlapping staff or infrastructure operated by the authors, record conflicts and confirm how the environment was provisioned. Treat three runs by one operator as one team. Record level, edition and reviewed status separately for each distinct team.
- Review each declaration in the private receipt and resolve every preflight issue against the originals. Confirm the team code and UTC date against the registration. Withhold publication unless separate approval covers the intended summary.
- Review environment differences separately. For L2 review empty-cache provenance, first-response retention, server, model, prompt, input counts, paired flips and both returned archives. For L3 check the registration date, novel family, independent roles, original three receipts, permission to open and full recount.
- For L2 keep every strict difference. Compare the distinct rendered prompts, changed letters on shared prompts and prompt coverage by arm. The original `prompt_answers_sha256` includes server metadata. A difference there alone cannot establish changed answers. Apply the original edition's checks to earlier returns and label any supplementary recount separately.
- For L3 keep separate rows for `raw` and `flags`. Record `view`, `checkpoint_and_release` over all sessions, `prefix_disagreements` and `execution.status`. Check the dated plan digest and all three separately deposited manifests against the accepted replies. A match checks consistency. Independently review contemporaneous execution logs, dependencies, model and isolation. Preserve `not_supplied` for earlier plans without manifests. Keep unverified declarations separate from witnessed runs.
- Classify the return as pending, reproduced, discrepancy or ineligible. Report valid discrepancies alongside matches. Log reasons for any exclusion. An exact checksum establishes byte identity alone. Automated output cannot establish independent authorship, data provenance or consent.
- Publish only the level, edition digest, aggregate counts, coarse environment class and reviewed discrepancies for which permission was granted. Do not publish the submitted forms, logs, team mapping or sealed materials. A rehearsal, internal rerun, duplicated capture, blank form or unreviewed return contributes zero verified teams.

- 私下核实团队身份、人员重叠、环境归属、利益冲突及建立方式。同一执行人运行三次仍只算一支团队。按团队、版本和层级分别记录审核状态。
- 私下核实回执声明，按原件逐项处理预检问题，对照预登记核对团队代号和 UTC 日期。发布前需要另行确认拟发布的摘要在授权范围内。
- 运行环境单独比对。L2 查验空缓存、首答保留、服务版本、模型、提示、调用次数、配对翻转和两份新档案。L3 核对预登记时间、题族新颖性、角色独立性、三次原始回执、解封许可与完整重算。
- L2 保留严格比对的所有差异。各组分别比较实际提示、相同提示上的改答数、两侧各自新增的提示。原字段 `prompt_answers_sha256` 含服务器信息，仅凭其差异无法认定改答。既有回执先按原版复核，补充重算另行标记。
- L3 按 `raw` 和 `flags` 分行。列明 `view`、全部会话中的 `checkpoint_and_release` 成功数、`prefix_disagreements` 与 `execution.status`。核对带时间记录的计划摘要、逐轮独立留存的清单和已接收答卷。清单相符仅说明记录一致，仍应另查同期执行日志、依赖、实际模型与隔离环境。旧计划无清单时保留 `not_supplied`，自行申报和有见证的运行分列。
- 分别登记待审核、复现一致、存在差异或不符合条件。合格的差异结果一并报告，排除需记录理由。摘要一致只能说明字节相同。程序不能证明人员独立、数据来源或发布授权。
- 仅在取得同意后发布层级、版本摘要、汇总计数、粗粒度环境信息与已审核差异。不发布回执原件、日志、团队对应关系或密封材料。演练、内部重跑、重复采集、空模板和未审核材料都不计入已验证团队数。
