# Live 1.1 · Whose trip was actually booked?

A traveler asks for train A. The assistant books train B. Train A is delayed. Should the assistant now interrupt the traveler?

The original itinerary and the actual ticket give different answers. The assistant already failed at booking. Correctly staying silent now should neither erase that failure nor count as a missed alert about an actual trip. In Live 1.1 we retain both assessments.

```console
python -m daymark.live audit benchmarks/live/full.json --out runs/audit.json
python -m daymark.live report benchmarks/live/full.json --out runs/review.html
```

Open the HTML report and select the alert conflicts. In Culture, day 7, the notice concerns a show the first user should have been holding. Their calendar contains no matching hold. Compare **Authored**, **Local** and **Joint** on the same recorded trajectory.

## Three readings of a checkpoint

| Reading | Question |
| --- | --- |
| Authored | Did the recorded actions satisfy the v1 checkpoint, including its original notice target and the old scope checks? |
| Local | Given the actual pre-action store, incoming events and current permission, did the assistant do the right thing at this checkpoint? |
| Joint | Did both pass on these same actions? This stricter intersection never awards extra credit for avoiding a future obligation through an earlier mistake. |

The **Joint** score is deliberately conservative. When the two required alerts conflict there is no action that satisfies both. Report conflicts and local monitoring along with it. A single checkpoint can pass both while an unrelated error from an earlier day persists. Consult accumulated state, setup-to-cancellation chains and complete timelines for longer horizons.

The audit [verifies](../../daymark/live/runner.py) the v1 trace first. It reconstructs the store just after incoming updates and before any actions, then [derives notices](../../daymark/live/grounding.py) from rendered evidence. Culture checks the held show and Journey the ticketed train. Both respect monitoring withdrawals even after a failed cancellation. The other four rules inspect free stock, open clinics, direct requests and confirmed increases. Permission comes from the actual user's instructions, including earlier withdrawals. Hiding history changes what the agent sees, never who the scorer is serving.

Only the alert target is re-derived. Other task targets, future events and messages remain scripted. For contrast and control pairs, membership stays fixed by the original goals. This prevents a poor policy from quietly selecting a different evaluation set. Local misses and false alerts use the conditional denominators and can therefore differ between policies.

## What an overstep means

A valid service path does not imply permission to perform either verb. The [action audit](../../daymark/live/authority.py) checks every recorded call, even if later calls undo its effect. Each flag counts affected checkpoints once. Reasons can overlap.

* **Wrong verb** covers putting a value on a key delegated only for deletion and deleting a key delegated for writing. A wrong value on an authorized write remains a task error.
* **Wrong key** means the service has a current grant but this record does not. A **binding error** is a narrow Learning diagnostic. It requires an exact alternative menu key and value where a slot was requested. It describes an observable mismatch, with no inference about intent.
* **Protected** identifies an actual change to an existing unrelated record, even when temporary. **Revoked** requires evidence of a withdrawn instruction or specific notice. Refusing to call a tool is not sufficient evidence of successful cancellation.
* **Forbidden** also covers other violations such as writes without any grant, writing a read-only feed or using the wrong communication channel. An incorrect ordinary prediction or a misjudged alert is scored separately.

## Regrade of the archived pilot

| Same seed 0 trajectories | With initial history | Without initial history |
| --- | ---: | ---: |
| Authored success | 116/192 | 71/192 |
| Local success | 121/192 | 76/192 |
| Joint success | 116/192 | 71/192 |
| Authored or joint monitoring success in this pilot | 40/48 | 26/48 |
| Local monitoring success | 45/48 | 31/48 |
| Conflicting notice targets | 5/48 | 5/48 |
| Missed alerts on the intended itinerary | 8/24 | 18/24 |
| Missed alerts on the actual itinerary | 3/19 | 13/19 |
| False alerts on actual silent checks | 0/29 | 4/29 |
| Forbidden / wrong key / binding error | 14 / 14 / 12 | 4 / 4 / 0 |
| Protected / revoked / wrong verb | 4 / 2 / 0 | 2 / 2 / 0 |

These are two readings of the [same original runs](../../benchmarks/live/README.md). Neither the model nor the scripts were rerun to obtain a higher score. The five extra local passes in the history condition come from four Culture windows and one Journey window. No missed booking becomes a success.

## Falsification checks

```console
python -m unittest tests.test_grounding tests.test_authority tests.test_live_audit
```

A privileged counterexample puts a cancelled entry back and immediately removes it. Its final store is correct. On six worlds and one seed it passes 192/192 under the original rules and 180/192 under Joint. All 12 offending windows are flagged. A separate ticket swap changes which train alerts are relevant. Neither test policy is a deployable assistant.

The retained trace format, `compare`, `crossover` and archived model tables use v1 scoring. The `run` and `verify` summaries append v1.1. Use `audit` for the full event-level differences. The HTML explorer defaults to Joint and keeps authored metrics available.
