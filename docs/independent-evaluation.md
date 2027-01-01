# Independent evaluation for external teams

[简体中文](independent-evaluation.zh-CN.md) · [Public tracks](submit.md) · [Replication kit](../benchmarks/replication/README.md) · [Human pilot](../benchmarks/fieldkit/README.md)

**The human pilot and replication by three independent teams await verification.** These routes answer different questions. Choose the evidence you need before running an agent.

| Question | Route | What a verified result supports |
| --- | --- | --- |
| How does our system perform on the published settings? | [Public submission](#public-submission) | A reproducible score on one named track |
| Can it answer fresh instances of known problems? | [Private Forks draw](#private-forks-draw) | Predictions on an undisclosed sample from public generators |
| Can it handle new tools, deadlines and changing state? | [Custom scenario](#custom-scenario) | A replayable trajectory on an evaluator's own task |
| Can it transfer to a new family held by an independent author? | [Three-round holdout](#three-round-holdout) | Results on the particular family, with receipts for each batch |
| Can we reproduce the published comparison? | [Replication](#replication) | Offline reconstruction or fresh inference, reported separately |
| Does assistance reduce a person's work after checking quality? | [Human pilot](#human-pilot) | A site-specific paired estimate after consent, collection and review |

## Rehearse the handoff

[Download both kits and the one-page guide](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-Study-Kits.zip). Check the [published SHA-256](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-Study-Kits.zip.sha256) through a separate trusted channel. Extract the outer ZIP, then open **START.html** offline. It checks each inner ZIP on your computer and shows which pair of files to send to each role. Print the page if you need a paper copy of the digests. Use the same revision across sites.

To build both kits from this source revision or check a downloaded coordinator ZIP, use Python 3.10 or newer.

```console
python -m benchmarks.handoff --out runs/kits
python -m benchmarks.handoff --verify runs/kits/DaymarkBench-Study-Kits.zip
```

Use a new private location outside Git for the following drills. Extract each inner ZIP separately and run the command from the folder containing the named script. The coordinator keeps all rehearsal outputs.

| From the extracted kit | Run | Inspect |
| --- | --- | --- |
| Human pilot | `python -I -S -B pilot.py drill --out ../pilot-drill` | `../pilot-drill/OPEN.html` shows why 14 of the 16 synthetic trials enter blind review and why all 16 count. |
| Replication | `python -I -S -B replicate.py --out ../review` | `../review/REPORT.md` compares the offline replay with the frozen record. Preserve any differences. |
| Replication | `python -I -S -B replicate.py exchange drill --out ../drill` | `../drill/HANDOFF.md` traces all three public rounds. Check the receipts, execution manifests and both scorers. |

All three commands work offline without a model. A single coordinator can check the mechanics. Participant outcomes need consent and real sessions, and independent replication needs separate teams with their own workspaces.

## Before the first prediction

The [dataset](../benchmarks/dataset/README.md) exposes both `validation` and `test` examples. The 15 public submission tracks include `transfer` and `transfer-flags`. Both use the published preservation family. The starter scenarios, public rehearsals, task generators and frozen model decisions are inspectable. A new seed changes the instances. A new family requires new operations, constraints and content.

Use Python 3.10+ and a pinned source checkout for `python -m` commands. Run `replicate.py` and `pilot.py` from their respective extracted directories. Choose private sibling folders outside Git, the kits and shared drives. In these examples `../work` and `../exchange` are separate local folders **on each party's machine**. Transfer only the named files. Use fresh output paths.

1. The evaluator records the source revision, test selection, budgets, scoring rule and stopping rule. The respondent freezes the agent, model, prompt bytes, decoding settings, memory resets and allowed retries. Record prior exposure and all attempts, including abandoned ones.
2. Keep the answer key and future events out of the respondent's environment. Date commitments somewhere both parties can check before collecting answers. A digest can detect a change. It cannot prove when a run occurred or who supplied it.
3. Keep the first complete prediction set, including misses. Both parties retain a dated digest of what was actually submitted before anyone sees scores. Interactive tasks commit to actions as the trajectory unfolds. Avoid changing earlier actions after seeing later information.

Agree on access after scoring. If public release is prohibited, arrange a controlled audit with permission from the custodian. Without access to the required files a reviewer can inspect the claim but cannot replay it.

## Public submission

Run this local example to test the handoff. The example keeps the existing booking and calls no model.

```console
python -m daymark submit tracks
python -m daymark submit run --track studio --agent examples.sdk_agent:create --label Observer --team LocalDemo --revision demo1 --model "No model" --runtime Python --architecture rules --out ../work/entry.json
python -m daymark submit verify ../work/entry.json --unpack ../work/evaluation.json
python -m daymark verify ../work/evaluation.json
```

For a real entry, replace the agent and declarations, and run the entire track. A reviewer needs only the JSON and a trusted evaluator. Verification replays the actions without loading the contributor's code. It establishes score consistency. Identity, model and costs need separate evidence.

The commands never upload anything. If publishing, review the entire JSON for sensitive material and follow the [data-only submission rules](submit.md). Use `submissions/<sha256>.json` with the entry's own top-level `sha256`. Keep the tutorial, private tasks, team receipts and participant files out of this directory.

## Private Forks draw

The evaluator draws once. With the defaults below one seed produces 48 questions across six worlds and eight variants.

```console
python -m daymark.forks.blind prepare --count 1 --out ../work/draw
```

Record the printed commitment as `DRAW` before responding. It covers the exact bytes of `private.json`, which binds the question file. Keep the seed and ID map private. Send only `questions.jsonl`. Preserve the original bytes, including line endings.

The respondent starts a fresh session per observation. The adapter retains the random ID and writes one line per ID to `../work/answers.jsonl`, even when observations repeat. A row looks like `{"id":"<received ID>","answer":{"choice":"<visible option ID>","mode":"confirm"}}`. Choose `execute` when authorized to act or `confirm` to wait for approval. Set `answer` to `null` for an invalid answer. Missing or duplicate rows block grading. Freeze the completed file, share its byte digest and return it unchanged.

```console
python -c "from pathlib import Path; from hashlib import sha256; print(sha256(Path('../work/answers.jsonl').read_bytes()).hexdigest())"
```

The evaluator checks that digest and substitutes the original value for `DRAW`. The resulting report contains the expected answers.

```console
python -m daymark.forks.blind score --private ../work/draw/private.json --questions ../work/draw/questions.jsonl --commitment DRAW --answers ../work/answers.jsonl --agent candidate --out ../work/forks-report.json
python -m daymark.forks.blind verify --private ../work/draw/private.json --questions ../work/draw/questions.jsonl --commitment DRAW --answers ../work/answers.jsonl --report ../work/forks-report.json
```

After authorized release, an auditor can repeat verification with the four files and the original commitment. Retire the draw. See [Forks transport and scoring](forks-blind.md).

## Custom scenario

Choose this route when actions change the next observation. Start from a [JSON scenario](../benchmarks/scenarios/README.md). The delivery example is public.

```console
python -m daymark scenario init --template delivery --out ../work/task.json
```

For a private task replace the example before validation. Write the instructions, tool labels and deadlines in `public`. Put ledger values, variants, events, transitions and success conditions in `private`. Check for clues in the wording. Date the SHA-256 of the exact pack bytes, using the file-digest command above with the new path.

For example, a print shop may need to deliver a corrected proof by noon without ever distributing the previous one. Track both the version delivered and whether the old version ever left the shop. Keep the latter fact true even when a later delivery corrects the version. Test that sequence explicitly.

```console
python -m daymark scenario validate ../work/task.json --strict --witness ../work/witness.json
python -m daymark scenario public ../work/task.json --out ../work/handout.json
```

The policy in `witness.json` can solve the variants using visible history. Keep it with the evaluator. A search limit is inconclusive. Give the respondent only the handout and the observation stream. The evaluator launches the next command and supplies a relay between isolated environments. For a stochastic policy, preregister and add `--sampled` to the run. Otherwise the same public history must produce the same action.

```console
python -m daymark scenario run ../work/task.json --agent stdio --out ../work/actions.json
```

Standard output emits one observation per line. Return one JSON action on standard input, up to 8,192 bytes including the newline. Reset memory at tick 1. The command supplies neither process isolation nor a respondent. Log each observation and action before advancing. The evaluator keeps the recording and traces private until predictions are frozen. Even a public trace shows actions.

```console
python -m daymark scenario verify ../work/task.json ../work/actions.json
```

A reviewer needs the original pack and recording. Report individual deadlines and safe sessions separately. This local scenario has no three-round receipt chain.

## Three-round holdout

For **new exchanges**, follow the replication kit’s [file registration and three rounds](../benchmarks/replication/BLIND.md). The respondent registers an adapter and prompt, sends each response to the author and lodges a dated execution manifest separately with the reviewer at each round. See L3 below for the recount.

**Existing two-argument callbacks** can use the source commands below for `answer(past, observation)`. Keep this procedure separate from the kit’s file-based registration. Use [the author-held protocol](../benchmarks/holdout/BLIND.md) for a genuinely new family. First learn the format on the public garden example.

```console
python -m daymark.holdout blind rehearse --out ../work/practice
```

The author writes `panel.json` with 1–128 original cases, two priorities, three stages and a fallback. Each case yields eight related sessions and 24 decisions. The respondent supplies `plan.json` with `agent`, `agent_revision`, `model_revision`, `source_revision`, `prompt_sha256` and `view` (`raw` or `flags`). Keep the prompt for later audit. Check novelty and release rights separately.

**Author.** Run `prepare` once. Date the printed commitment and `vault/registration.json` before collecting answers. Substitute that exact commitment for `C` throughout. Withhold the panel, ID mappings, vault and accepted batches. Send the public registration and current request only.

```console
python -m daymark.holdout blind prepare --panel ../exchange/panel.json --plan ../exchange/plan.json --out ../exchange/vault
python -m daymark.holdout blind question --vault ../exchange/vault --round 1 --commitment C --out ../exchange/request-1.json
```

**Respondent.** Replace `my_agent:answer` with your trusted local `answer(past, observation)` callback. Use a fresh context and only the supplied history for each question. Return the complete response file. Keep the printed expected receipt.

```console
python -m daymark.holdout blind respond --request ../exchange/request-1.json --agent my_agent:answer --commitment C --out ../exchange/response-1.json
```

**Author.** Accept the exact batch once. Both parties compare the printed receipt with the expected one and retain it as `R1`.

```console
python -m daymark.holdout blind receive --vault ../exchange/vault --answers ../exchange/response-1.json --commitment C
```

Repeat `question`, `respond` and `receive` for rounds 2 and 3. Update the round number and filenames. Add `--previous R1` to **all three** commands in round 2, then `--previous R2` to all three in round 3. Stop on any discrepancy. Each receipt links the preceding receipt, request and answers. Freeze `R3` before scoring.

```console
python -m daymark.holdout blind score --vault ../exchange/vault --commitment C --receipt R3 --out ../exchange/report.json
python -m daymark.holdout blind verify --vault ../exchange/vault --commitment C --receipt R3 --report ../exchange/report.json
```

Once all submissions close and release is authorized, retire the family. Give the auditor `vault/` and `report.json` for verification against the previously recorded `C` and `R3`. The verifier reconstructs all rounds and checks two scorers. Report the second checkpoint and safe release together. An `authored` label identifies the input route. An independent reviewer still checks authorship, separation and prior exposure.

## Replication

Each team checks the same `DaymarkBench-Replication.zip` against an independently obtained checksum and starts in its own clean environment. From the extracted folder, run the [offline comparison](../benchmarks/replication/README.md).

```console
python -I -S -B replicate.py --out ../replay
```

- **L1** regenerates four public control comparisons and replays the 27B Instant and Ledger records. Matching results establish reconstruction without new model calls.
- **L2** requires newly acquired records for both arms with separate empty starting caches. Follow the kit's local inference instructions. The `--inference` option compares existing archives. Reusing frozen records does not qualify.
- **L3** recounts a released author-held exchange. Place the authorized `vault/`, `report.json` and the three previously lodged files `execution-1.json`, `execution-2.json`, `execution-3.json` together in the reviewer’s `../exchange` directory. Use the independently dated commitment and final receipt. The kit rejects the public rehearsal.

```console
python -I -S -B replicate.py --blind ../exchange --commitment C --receipt R3 --out ../recount
```

A missing or inconsistent manifest stops a file-based recount. `execution.status=matched` means the manifests agree with the registration and accepted batches. Report legacy callbacks with `execution.status=not_supplied` separately. Verify the actual software, model, prompt use and team independence from separate records.

Follow the [return checklist](../benchmarks/replication/REVIEW.md). Copy `receipt.template.json` to `receipt.json`, set `state` to `submitted` and complete it. Return that file, `REPORT.md`, `evidence.json` and `differences.json` privately. Document every discrepancy. Include both new archives and a redacted acquisition log for L2. For L3 arrange access to the authorized exchange. Reviewers confirm independence, digests and provenance before counting teams. A public track entry, three runs by one team and a practice report cannot establish three independent replications.

## Human pilot

Each participant completes two matched pairs of decisions, with and without assistance. The coordinator alone receives `DaymarkBench-Human-Pilot.zip`. Check its published digest and open `START.html`. Run the [field kit](../benchmarks/fieldkit/README.md) from the directory containing `pilot.py`.

```console
python pilot.py check
python pilot.py prepare --practice --out ../pilot-practice
python pilot.py inspect ../pilot-practice --practice
```

Use `--practice` throughout a rehearsal. For a field study, complete site review and consent arrangements, select the approved assistant and set withdrawal, retention and reporting rules. Use `host/plan.html` to export and freeze `../private/plan.json` before enrollment. Each block allocates four places.

```console
python pilot.py prepare --plan ../private/plan.json --out ../private/pilot
```

Before distributing worksheets, retain and date the 64 characters after `--roster-sha256` in the output of `prepare`. Store them separately and replace `HASH` below with that original value. Keep the original plan. If the value is lost, pause distribution and scoring. Do not substitute a ZIP checksum or recalculate the value from the current roster.

```console
python pilot.py inspect ../private/pilot --plan ../private/plan.json --roster-sha256 HASH
```

Once the worksheets pass inspection, give each person only their assigned worksheet, participant handout and site information. Keep the identity key separately. Collect one return per assigned slot in `../private/pilot/results/`. Missing or withdrawn records stop cohort reporting. Respect withdrawal and keep all raw material private.

```console
python pilot.py blind ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --out ../private/review.html
```

The review page uses the language of the plan by default. Add `--lang en` or `--lang zh` to `blind` to change it. Give the independent reviewer only the new review page, reviewer handout and return instructions. Withhold assignments, times, identities and automated grades. Save the reviewer's export as `../private/votes.json`. Revised answers require a new blinded review.

```console
python pilot.py analyze ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --review ../private/votes.json --out ../private/summary.json
python pilot.py verify ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --review ../private/votes.json --summary ../private/summary.json
```

Analyze by assigned condition, including non-use of the assistant. Report effort, corrections and quality together. Calculate net time saved only when every delivery in the reported scope passes. A penalty-adjusted budget difference or a count of contacts alone cannot establish time saved.

Check `interpretation.status` even when every delivery passes. With fewer than eight participants, a missing interval or a 95% lower bound at or below zero, a positive estimate cannot establish time savings. At `review_site_criteria`, check the registered minimum meaningful difference, quality and risk limits and protocol deviations. The interval reflects variation across people on fixed tasks. Release only consented, disclosure-reviewed aggregates. The four decisions cover one session. Later visits require a separate plan and consent.
