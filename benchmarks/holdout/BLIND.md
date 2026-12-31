# Three rounds with an external task author

[简体中文](BLIND.zh-CN.md) · [Scoring rules](README.md) · [Exchange code](../../daymark/holdout/blind.py)

An author supplies a new task family as data and keeps the hidden assignments. The respondent gets only the current batch and the earlier observations and actions for each decision. A verifier can later reconstruct the complete exchange from the released vault and two previously recorded digests.

## Rehearse locally

```console
python -m daymark.holdout blind rehearse --out runs/holdout-example
```

Open `example.json`, `plan.json`, the three pairs of requests and responses, `report.json` and the `vault` in that directory. Both roles run locally on a public irrigation case. The report identifies this as `rehearsal`. Its IDs and receipts change on each draw. The full exercise uses eight sessions and 24 decisions. Add `--view flags` to show the eligibility of every candidate.

## Write a new family

Keep the following material in private directories outside Git. Use distinct environments for the two participants. Begin with the example's JSON structure. The author supplies genuinely new operations, constraints and content. The exchange accepts only data. The curator never executes the respondent's adapter.

| Field | Required content |
| --- | --- |
| Panel | `family` and `cases`. Use 1–128 distinct cases with the same service sequence and priority names. |
| Each case | `brief`, two distinct `priorities`, a historical value `history` drawn from them, three ordered `stages` and an alternate last stage `fallback`. |
| Each stage | A distinct `service`, a short `task`, 2–8 `rules` and a `menu` of 4–12 plans. |
| Each plan | A unique `id` and 3–16 nonnegative integer columns, including both priorities. Use identical columns within each stage. Reserve `eligible` for the renderer. |
| Each rule | `terms` maps column names to nonzero integer coefficients from −100 to 100. Compare their weighted sum with `limit` using `op` equal to `<=` or `>=`. Later stages support an optional tighter `after_rescue` bound. |

Use lowercase identifiers starting with a letter, followed by letters, digits or underscores, up to 40 characters. Each stage must contain both feasible and infeasible plans. The optimal sets for the two priorities must be disjoint, including after rescue. A tighter limit must remove a previously feasible plan in each later stage, including the fallback. The simulator enumerates all eight priority, authority and service branches. Leave target IDs and hidden branch labels out of the menu and prose.

The validator rejects built-in family and service names and rule structures copied directly from the two released families. The organizer still needs to review semantic novelty, accidental clues, consent to release, licensing and prior exposure.

The respondent supplies `plan.json` containing six public strings. Set `agent`, `agent_revision`, `model_revision`, `source_revision`, `view` (`raw` or `flags`) and `prompt_sha256` (64 lowercase hexadecimal characters). Hash the exact fixed prompt bytes and retain the prompt for later verification. Register generation settings and any additional limits in a dated experiment record. Each draw has one rendering, one submission per round and two user reviews per session.

## Freeze and exchange

The following shell commands show separate roles. Replace uppercase placeholders with real values. Use a fresh output file for each step. Commands for `prepare` and `receive` print a single digest.

**Curator.** Freeze the draw and publish `vault/registration.json` and the printed commitment in a dated location before collecting any responses. Keep the rest of the vault private.

```console
python -m daymark.holdout blind prepare --panel panel.json --plan plan.json --out vault
python -m daymark.holdout blind question --vault vault --round 1 --commitment HASH --out request-1.json
```

**Respondent.** Check the public registration and the recorded commitment. Take only the question file. Run an explicitly selected local function such as `my_agent:answer`. Return the response file. A built-in policy name such as `constraints` is also accepted for practice.

```console
python -m daymark.holdout blind respond --request request-1.json --commitment HASH --agent my_agent:answer --out response-1.json
```

The function accepts `answer(past, observation)` and returns one action using the [public contract](README.md). Each element of `past` contains the earlier `observation` and normalized `action`. The callback receives no transport ID, seed or branch label. Start an independent inference context for each question and include only its own history. Each invalid model answer becomes JSON `null` and remains in the denominator. A whole response with missing, duplicate or unrecognized IDs is rejected.

**Curator.** Accept the exact batch, publish the returned receipt and use it to create the next questions. The respondent should compare it to the expected receipt printed by `respond` before proceeding. Any discrepancy warrants checking the original batch before the next round.

```console
python -m daymark.holdout blind receive --vault vault --commitment HASH --answers response-1.json
python -m daymark.holdout blind question --vault vault --round 2 --commitment HASH --previous RECEIPT1 --out request-2.json
```

For rounds two and three, add `--previous RECEIPT1` and then `--previous RECEIPT2` on **all three** commands `question`, `respond` and `receive`. Use the matching round numbers in file names. Keep every published receipt. New random IDs and reordering prevent a stable row number from encoding an assignment. Related inputs can still be recognizable.

## Open and verify

After freezing the third batch, record its receipt independently. The curator computes the report. Once authorized for release, retire this task family from future blind tests, open the vault and share the report. A verifier uses the original public commitment and final receipt from the dated record.

```console
python -m daymark.holdout blind score --vault vault --commitment HASH --receipt RECEIPT3 --out result.json
python -m daymark.holdout blind verify --vault vault --commitment HASH --receipt RECEIPT3 --report result.json
```

The commitment binds the public registration and a private digest covering the panel and randomized IDs. Each receipt covers the preceding receipt, the reconstructed request and submitted answers. Hashes of JSON objects use sorted keys and compact UTF-8 serialization. The verifier validates all three batches and recomputes results with two scoring implementations. A changed plan, question, action or score breaks verification.

The label `authored` records the input route. The organizer is responsible for verifying authorship, separation between respondents, model identity and timing. Keep a dated record of all draws and abandoned runs. The exchange can check actions and review limits, while token use and inference calls need separate instrumentation.
