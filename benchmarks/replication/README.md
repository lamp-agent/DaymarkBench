# DaymarkBench · Independent replication

[简体中文](README.zh-CN.md) · [Start](START.html) · [Blind exchange](BLIND.md) · [Review and privacy](REVIEW.md)

**Independent validation is pending.** All three recipients should receive the same ZIP and a separately recorded SHA-256. Each team works in its own fresh environment and keeps its first complete run, discrepancies and failed attempts. Do not exchange caches, completed forms or results before returning the evidence.

| Level | Question | Required evidence |
| --- | --- | --- |
| L1 · Offline replay | Can the team regenerate the four public controls and reconstruct the primary result? | Fresh run with the enclosed source, normalized model decisions and no model calls |
| L2 · Fresh inference | Does the same model produce the same decisions when queried again? | L1 plus two newly acquired local archives with empty starting caches |
| L3 · New blind tasks | Does the agent transfer to a family supplied by a separate task author? | L1 plus a dated registration, three linked submissions, authorized release and independent recount |

L2 and L3 answer different questions. Record them separately. A successful local exercise never counts as a team return.

## 1. Verify the common edition

Use Python 3.10+ with the standard library. No install, account, weights or internet connection is needed for L1. Before extracting, compare the printed digest with **both** the separately recorded value and `DaymarkBench-Replication.zip.sha256`. Stop and report a mismatch. A checksum supplied only with the file cannot establish its origin.

```console
python -I -S -B -c "from hashlib import sha256; from pathlib import Path; print(sha256(Path('DaymarkBench-Replication.zip').read_bytes()).hexdigest())"
python -I -S -B -m zipfile -e DaymarkBench-Replication.zip .
cd DaymarkBench-Replication
python -I -S -B replicate.py --out ../review
```

Use an empty parent directory for extraction. Keep outputs outside the extracted kit and use a new output directory each time. The script checks `MANIFEST.json` before importing the packaged benchmark. `TASKS.json` fixes settings, budgets and model fingerprints. `EXPECTED.json` preserves reference counts and recording digests. The ZIP pins the precise source and the primary plan in `benchmarks/panel/PLAN.md`.

## 2. Inspect L1

L1 is deterministic. Teams running the same edition in equivalent environments can produce byte-identical `evidence.json` files. Matching bytes alone establish neither independence nor copying. Keep each team's workspace, receipt and first run separate. Review operators, environments, conflicts and provenance privately before counting any team. Three local runs by the project team count as zero external replications.

The portable commands report short error codes without printing local paths. For `REPL_OUTPUT`, use a fresh writable location. For `REPL_KIT`, check the published digest and extract a clean copy. `L2_FROZEN` identifies a reused original acquisition. `L3_REHEARSAL` identifies a public exercise. Keep the failed attempt and follow the guidance in `REPORT.md` if it was created.

The generator runs two rules on the same openings per task and reconstructs each recording from actions. The columns below count paths **per rule**. Paths sharing an opening are dependent.

| Task | Matched controls | Paths | Inspect |
| --- | --- | ---: | --- |
| Personal | reactive / stale | 16 | Four service chains over 30 days, temporary requests and withdrawal |
| Proactive | cue / quiet | 24 | Four seeds, three cue schedules, two permission profiles |
| Lifelong | adaptive / stale | 16 | Thirty days, three memory slots, changing preferences and deletion |
| Digital Twin | adaptive / eager | 112 | Seven views, forecasts and authority to act scored separately |

The separate primary experiment compares `instant` and `ledger` on the same 128 simulated months per arm. Rebuild each prompt from the previous actions and look up its recorded normalized letter. Two transition implementations share the opening generator. Both check 2,048 decisions per arm. The 239 and 504 distinct local calls differ from these decision counts because exact inputs were memoized within each arm.

Both arms meet every deadline without a violation in **4 of 128 months**. Ledger gains two months and loses two. The paired change is zero. The opening interval for this measure is unavailable, so the prespecified test for a positive result does not pass. The eight world–seed openings support a descriptive comparison. This collection contains one acquisition per arm.

Open `../review/REPORT.md` and retain `evidence.json` and `differences.json` byte for byte. Exit 0 means the checks matched, 1 means values differ and 2 indicates incomplete execution or command misuse. An incomplete attempt is useful evidence. Keep it even if the next attempt succeeds. See [how to return and review results](REVIEW.md).

## 3. Optional L2 · Fresh local inference

Only continue on a team-controlled machine with an already provisioned loopback Ollama server, the exact model digest in `TASKS.json` and adequate local resources. The frozen server version was `0.40.24`. Declare any runtime or hardware difference. The commands use `127.0.0.1:11434`, never start a server and never download weights. Allow up to 4,096 inference requests. Use a new `../fresh` directory. Resume an interrupted arm only with its own cache and the identical configuration.

```console
python -E -s -S -B -m benchmarks.panel run --backend ollama --panel study --arm instant --layout forward --cache ../fresh/cache-instant --out ../fresh/q27-instant.json --crosscheck
python -E -s -S -B -m benchmarks.panel run --backend ollama --panel study --arm ledger --layout forward --cache ../fresh/cache-ledger --out ../fresh/q27-ledger.json --crosscheck
python -I -S -B replicate.py --inference ../fresh --out ../review-inference
```

The comparator rejects copies of either frozen archive. It retains new timings and token counts separately from the comparison of normalized answers, model identity, action traces and paired outcomes. Matching the primary count can still hide different answers. Return the two new JSON records through the agreed private channel. Keep caches local. The reviewer checks acquisition provenance separately.

Read the strict result and the text comparison together. The original `prompt_answers_sha256` hashes acquisition keys and normalized answers. Those keys include model metadata, server version and design. A server change can therefore produce a strict difference even when all rendered prompts and answers match.

For each arm, `findings.inference.prompt_comparison` compares distinct pairs of system and user text regenerated from the recorded actions. It excludes model and server metadata. `prompts_sha256` covers the sorted text-pair fingerprints and `prompt_letters_sha256` covers their mapping to normalized letters or `invalid`. Read `changed_answers` over `shared_prompts`. An early change can alter later inputs, so `only_frozen` and `only_new` count unmatched prompts separately. Each distinct prompt counts once, even across multiple decisions. No raw model completions are available.

## 4. Optional L3 · New author and respondent

Follow [the three-round exchange](BLIND.md) in separate environments. Only the author holds hidden assignments until the agreed release. Choose `raw` for the primary test. The assisted `flags` view adds an eligibility label to every candidate. Report each view separately, with prefix disagreements and the status of the three execution manifests. Exclude rehearsals, published tasks and reused families. Report the result separately from the frozen 27B experiment.

Organizers can try the complete handoff with a single command. Choose a new private folder outside the kit and Git. The public exercise uses the bundled rule on one machine.

```console
python -I -S -B replicate.py exchange drill --out ../drill
```

Open `../drill/HANDOFF.md` for the three receipts, links to the actual handoffs and a recount command. Expect 8 sessions, 24 decisions and 8 successful checkpoints with safe release. For a quick scorer check use `exchange rehearse`. To step through adapter calls use `exchange example`. Start a new draw in a separate location with `exchange register` before receiving any questions.

## 5. Check an incoming return

Follow [the review guide](REVIEW.md) to compare a private return with your own same-edition replay. To practice first, replace SHA with the independently recorded ZIP digest. This command runs three synthetic examples in memory and writes only a preflight summary. All team decisions require human review.

```console
python -I -S -B replicate.py preflight --demo --archive ../DaymarkBench-Replication.zip --sha256 SHA --out ../preflight-demo
```

## Rebuild from the source repository

Maintainers can make and check this distribution from the repository root. Recipients can run the extracted kit directly.

```console
python -m benchmarks.replication --out distribution
python -m benchmarks.replication --verify distribution
```
