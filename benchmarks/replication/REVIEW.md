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

## Reviewer / 复核人

An L1 replay has no random run identifier. Two independent teams can produce byte-identical evidence in equivalent environments. Treat a repeated digest as a reason to check provenance, without accepting or excluding a team on that basis alone. Keep team mappings and private records separate.

L1 回放没有随机运行编号。同等运行环境下，两支独立团队可能生成逐字节一致的证据。摘要相同时请核对来源，不能仅凭摘要相同就认定或排除某支团队。分开保管团队代号映射和私下核实记录。

- Verify the team's identity privately, check for overlapping staff or infrastructure operated by the authors, record conflicts and confirm how the environment was provisioned. Treat three runs by one operator as one team. Record level, edition and reviewed status separately for each distinct team.
- Rehash the ZIP, `MANIFEST.json`, `evidence.json` and `differences.json` from their original bytes. Compare the four digests to the receipt, the release record and the file inventory. Require complete fields and `state=submitted`. The example below computes the digests for a return in `../returned`.
- Re-run the corresponding command on an independent copy. Compare the exact `findings` objects and difference paths. Compare environment fields separately. For L2 review empty-cache provenance, first-response retention, server, model, prompt, input counts, paired flips and both returned archives. For L3 check the registration date, novel family, independent roles, original three receipts, permission to open and full recount.
- For L2 keep every strict difference. Compare the distinct rendered prompts, changed letters on shared prompts and prompt coverage by arm. The original `prompt_answers_sha256` includes server metadata. A difference there alone cannot establish changed answers. Apply the original edition's checks to earlier returns and label any supplementary recount separately.
- For L3 keep separate rows for `raw` and `flags`. Record `view`, `checkpoint_and_release` over all sessions, `prefix_disagreements` and `execution.status`. Check the dated plan digest and all three separately deposited manifests against the accepted replies. A match checks consistency. Independently review contemporaneous execution logs, dependencies, model and isolation. Preserve `not_supplied` for earlier plans without manifests. Keep unverified declarations separate from witnessed runs.
- Classify the return as pending, reproduced, discrepancy or ineligible. Report valid discrepancies alongside matches. Log reasons for any exclusion. An exact checksum establishes byte identity alone. Automated output cannot establish independent authorship, data provenance or consent.
- Publish only the level, edition digest, aggregate counts, coarse environment class and reviewed discrepancies for which permission was granted. Do not publish the submitted forms, logs, team mapping or sealed materials. A rehearsal, internal rerun, duplicated capture, blank form or unreviewed return contributes zero verified teams.

```console
python -I -S -B -c "from pathlib import Path; from hashlib import sha256; print(*[(p.name,sha256(p.read_bytes()).hexdigest()) for p in map(Path,['../DaymarkBench-Replication.zip','MANIFEST.json','../returned/evidence.json','../returned/differences.json'])],sep='\n')"
```

- 私下核实团队身份、人员重叠、环境归属、利益冲突及建立方式。同一执行人运行三次仍只算一支团队。按团队、版本和层级分别记录审核状态。
- 按原始字节重算 ZIP、清单、证据与差异文件的摘要，对照回执、发布记录和文件清单。上方命令假设回传目录为 `../returned`。检查字段完整，状态已经改为 `submitted`。
- 在独立副本重跑对应命令，逐项比对 `findings` 与差异字段路径，运行环境单独比对。L2 查验空缓存、首答保留、服务版本、模型、提示、调用次数、配对翻转和两份新档案。L3 核对预登记时间、题族新颖性、角色独立性、三次原始回执、解封许可与完整重算。
- L2 保留严格比对的所有差异。各组分别比较实际提示、相同提示上的改答数、两侧各自新增的提示。原字段 `prompt_answers_sha256` 含服务器信息，仅凭其差异无法认定改答。既有回执先按原版复核，补充重算另行标记。
- L3 按 `raw` 和 `flags` 分行。列明 `view`、全部会话中的 `checkpoint_and_release` 成功数、`prefix_disagreements` 与 `execution.status`。核对带时间记录的计划摘要、逐轮独立留存的清单和已接收答卷。清单相符仅说明记录一致，仍应另查同期执行日志、依赖、实际模型与隔离环境。旧计划无清单时保留 `not_supplied`，自行申报和有见证的运行分列。
- 分别登记待审核、复现一致、存在差异或不符合条件。合格的差异结果一并报告，排除需记录理由。摘要一致只能说明字节相同。程序不能证明人员独立、数据来源或发布授权。
- 仅在取得同意后发布层级、版本摘要、汇总计数、粗粒度环境信息与已审核差异。不发布回执原件、日志、团队对应关系或密封材料。演练、内部重跑、重复采集、空模板和未审核材料都不计入已验证团队数。
