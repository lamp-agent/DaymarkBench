# From recurring bookings to a shared personal assistant

[简体中文](roadmap.zh-CN.md) · [Evidence inventory](../benchmarks/readiness.json) · [Paper](../paper/README.md) · [Results](https://lamp-agent.github.io/DaymarkBench/)

**2.0.0rc1 is a research release candidate.** The [stable SDK](https://github.com/lamp-agent/DaymarkBench/releases/tag/v1.9.0) is available separately. The candidate adds the paired model results, a paper with reproducible tables and figures, and materials for the two studies that still require outside participants.

## What the version numbers mean

The numbers below name development milestones. Changes from 1.3 to 1.8 shipped together in 1.9 and the 2.0 candidate. See [published versions](https://github.com/lamp-agent/DaymarkBench/releases) for the actual release tags.

| Milestone | Question | Evidence to inspect |
| --- | --- | --- |
| 1.3 · Delegation | Can the same assistant keep a recurring promise after a supplier change or withdrawal of authority? | [Bookings](../benchmarks/delegation/README.md), [session controls](../benchmarks/systems/README.md), [five workflows](../benchmarks/workflows/README.md) and [repeated inference](../benchmarks/panel/DRAWS.md). |
| 1.4 · Reliability | Does a changed score survive a menu reversal, changed wording or transfer to an unfamiliar task? | [Controlled perturbations](../benchmarks/reliability/README.md), [independent ledger](../benchmarks/crosscheck/README.md), [transfer](../benchmarks/holdout/TRANSFER.md), [public and private evaluations](independent-evaluation.md). |
| 1.5 · Proactive | When should an assistant check a second source, interrupt, act or wait? | [Needs and false alarms](../benchmarks/proactive/README.md), [repeated interruptions](../benchmarks/attention/README.md) and [changing invitations](../benchmarks/connections/RESULTS.md). |
| 1.6 · Lifelong | Does the assistant remember a correction, forget on request and use a renewed grant? | [Daily work](../benchmarks/lifelong/README.md), [history windows](../benchmarks/lifelong/TRADEOFFS.md) and [delayed renewal](../benchmarks/lifelong/delay.json). |
| 1.7 · Twin | Which personal evidence improves a prediction? Which answers are worth checking? | [Forecasts and spending authority](../benchmarks/twin/README.md), [cross-service evidence](../benchmarks/signals/REVIEW.md), [existing survey](../benchmarks/twin/SECOND_OPINION.md). |
| 1.8 · Human evaluation | How much time remains after checking, correcting and taking over a task? | [Pilot design](../benchmarks/human/PLAN.md) and [coordinator kit](../benchmarks/fieldkit/README.md). Enrollment and participant outcomes remain open. |
| 1.9 · Open benchmark | Can another developer run an assistant, inspect a difference and submit evidence? | [SDK](sdk.md), [standard submissions](submit.md), [custom tasks](../benchmarks/scenarios/README.md), [dataset export](../benchmarks/dataset/README.md), [replication kit](../benchmarks/replication/README.md). |
| 2.0 · Shared evaluation | What does completing one task cost another when both draw on the same user's attention? | [Joint calendar](../benchmarks/journey/README.md), [matched comparisons](../benchmarks/journey/ROBUSTNESS.md), [paper](../paper/manuscript.md) and [independent returns](../benchmarks/replication/REVIEW.md). |

## Candidate criteria

| Criterion | Target | Evidence in this edition |
| --- | ---: | --- |
| Core evaluations | 4 | Personal, Proactive, Lifelong and Twin. [Journey](../benchmarks/journey/README.md) runs all four on a 30-day calendar with 208 decisions per path. |
| Task domains | 10 | [Ten personal tasks](../benchmarks/dependencies/README.md) with distinct service rules and three deadlines. |
| Simulated services | ≥20 | 30 separately writable personal services, four alert services and three work-order services. Both latter groups include a parcel service with different state and rules. |
| Reproducible monthly paths | ≥10,000 | [13,824 booking paths](../benchmarks/coverage/README.md) across 864 openings and two booking domains. Sixteen branches share each opening. |
| Longest calendar | 365 days | The [Lifelong study](../benchmarks/lifelong/README.md) covers 30, 90, 180 and 365 days. |
| Model checkpoints | ≥15 | [15 paired menu tests](../benchmarks/panel/LAYOUT.md). The 27B model generates a constrained response. The other 14 score possible next tokens. |
| Agent systems | ≥5 | [Five tool-using workflows](../benchmarks/workflows/RESULTS.md), each with its own memory and review policy on the same local model. [Menu reversal and repetition](../benchmarks/workflow_order/RESULTS.md) use eight new openings. |
| Technical paper | ≥1 | [One manuscript](../paper/README.md), with source, recorded evidence and a rebuild command. |
| Stable SDK | 1 | [1.9.0](https://github.com/lamp-agent/DaymarkBench/releases/tag/v1.9.0), distributed as a Python wheel. |
| Public leaderboard | 1 | [Online results](https://lamp-agent.github.io/DaymarkBench/#leaderboard) with [15 public submission tracks](submit.md). |
| Completed human experiment | ≥1 | **0**. The [pilot materials](../benchmarks/fieldkit/README.md) include a synthetic rehearsal. |
| Independent replication teams | ≥3 | **0**. The [return protocol](../benchmarks/replication/REVIEW.md) requires independent execution and review. |

Run in a source checkout with Python 3.10 or later.

```console
python -m benchmarks.readiness --verify --require-local
python -m benchmarks.readiness --verify --require-final
```

The first check verifies the inventory, the matched archives and the local release criteria. It samples the booking catalog for replay. Run `python -m benchmarks.coverage --verify` to replay all 13,824 paths. The second check returns **1** while any criterion remains open. A changed inventory or invalid input returns **2**. See the [publication record](../benchmarks/publication/README.md) for the stable wheel and original board snapshot. The current board can gain rows after a release.

The inventory also rebuilds the two study kits and public observation histories. It runs the enclosed rehearsals in isolated Python processes. For a check of the actual download files, assemble the full set in a fresh directory and compare a second build byte for byte. This covers both kits, the dataset, the offline website, paper, tables and checklist. The [paper guide](../paper/README.md) explains the separate PDF and figure rendering check.

```console
python -m benchmarks.distribution --out runs/materials --complete
python -m benchmarks.distribution --verify runs/materials --complete
```

After downloading the 21 release attachments, you can also [check the whole release](../benchmarks/publication/README.md#check-every-candidate-attachment) from a clean Git checkout. That check includes the source archive, six standalone reports, SDK wheel and checksum list.

## What could change the decision?

1. **Run one participant study.** Before enrollment, finalize the private plan, contacts, permissions and stopping rule. Keep the roster fingerprint apart from the working copy. Use counterbalanced pairs, record withdrawals and retain takeover time. Complete independent blind grading and the planned analysis. Report poor outcomes as well as favorable ones. An existing survey supplies evidence about prediction only.
2. **Obtain three independent team reports.** Agree on an edition and a level with each team. A replay of the archived choices (L1), a fresh model run (L2) and a separate author's blind tasks (L3) support different claims. Preserve the original returns and failures, recount them independently and verify the teams' separation and publication scope. Three runs from one team count once.
3. **Update the evidence record.** Publish only authorized summaries. Review the accepted studies and team count, record the supporting reports and regenerate the inventory. Publish a final 2.0 release only after all criteria pass. Report the direction of each effect separately from whether a study was completed.
