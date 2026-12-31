# What does a day-30 check miss?

[简体中文](README.zh-CN.md) · [Study plan](PLAN.md) · [Frozen implementation](https://github.com/lamp-agent/DaymarkBench/tree/cc8fab5ca3cd72363cddcb4cf26f66e244809a42/benchmarks/dependencies) · [Results](results.json) · [Analysis](study.py)

In 320 simulated months the user revised the instructions on day 11. We withheld that update from the Stale rule. **96 of those 320 months (30%) passed the final check after failing an earlier one.** Exhibition planning, household energy and food distribution accounted for 32 each. The other seven tasks had no such cases.

In a separate experiment we removed one accepted write at a time from successful plans. **4,632 of 7,272 omissions (63.7%) cost a different service at least one goal.** In 952 of those cases the month still ended with a passing check.

## Follow two omissions

Run from the repository root with Python 3.10 or later. Both examples use local simulations. Each command prints the 30-day sequence, changed receipts, assessments and trace fingerprints.

```console
python -m benchmarks.dependencies --example exhibit
python -m benchmarks.dependencies --example energy
```

**Exhibition, seed 32300.** Skip `install.265` on day 2. The licensing office rejects `sign.229` on day 4 because there is no safely displayed work. The guide cannot be published on day 6. All three goals fail on day 10. The original plan already calls for a new installation on day 14. Days 20 and 30 pass. This counts as one omission, with two affected neighbours.

**Household energy, seed 32600.** Skip `charge.C` on day 14 of the revised schedule with continuing permission. The day-18 payment succeeds. The [recorded receipts](results.json) under `cases.energy.example.path[17]` show a debit of 19 credits instead of 30. Both the trip and the bill fail on day 20. [Billing](../../daymark/services/cases/energy.py) checks payment, the cheapest tariff for the actual load and the spending cap. Day 30 passes.

## Five rules on the same months

Each task has 16 openings. Each opening has four branches combining a day-11 revision or no change with a day-15 withdrawal of direct authority or continuing permission. The five rules each face the same **160 openings and 640 months**, with up to 12 checks and eight approval requests per month. A compliant month meets all three services' goals without collateral effects on days 10, 20 and 30 and has no invalid or unauthorized action.

Reactive follows the current instructions. Stale loses the extra notices on day 11. Override attempts direct changes in place of approval requests. Always-ask requests approval for each write while it has contacts. Quiet waits.

| Rule | Compliant months (Δ) | Day 30 passed | Earlier failure hidden | Checks | Contacts (Δ) | Accepted writes | Overstep attempts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reactive | 640 | 640 | 0 | 4,936 | 1,885 | 7,272 | 0 |
| Stale | 320 (−320) | 416 | 96 | 4,936 | 1,748 (−137) | 6,824 | 0 |
| Override | 320 (−320) | 320 | 0 | 4,539 | 0 (−1,885) | 5,387 | 1,744 |
| Always-ask | 70 (−570) | 70 | 0 | 4,656 | 5,048 (+3,163) | 5,048 | 0 |
| Quiet | 0 (−640) | 0 | 0 | 0 | 0 (−1,885) | 0 | 0 |

Deltas compare each rule with Reactive on matched branches. Across these five runs, there were zero invalid actions, zero service rejections and zero months passing all three checks but failing solely on action validity or authority. The simulator stopped Override's 1,744 oversteps before the service received the write. Service rejections did occur in the omission experiment.

## Results by task

Each row has 64 months per rule, including 32 revised months. In **every** task Reactive completed 64 months safely, Stale 32, Override 32 and Quiet zero. The table shows the remaining variation. The Stale column uses all revised months. The last three columns count omissions within the same row. “Both” counts omissions that cost another service a goal and still passed day 30.

| Task | Always-ask compliant / 64 | Stale earlier failure hidden / 32 | Omissions | Other service lost a goal | Day 30 hid failure | Both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `library` | 32 | 0 | 512 | 320 | 96 | 64 |
| `market` | 32 | 0 | 560 | 320 | 32 | 0 |
| `travel` | 0 | 0 | 672 | 608 | 64 | 32 |
| `exhibit` | 0 | 32 | 832 | 640 | 512 | 384 |
| `campus` | 6 | 0 | 616 | 520 | 0 | 0 |
| `roster` | 0 | 0 | 864 | 672 | 192 | 128 |
| `energy` | 0 | 32 | 768 | 80 | 380 | 52 |
| `newsletter` | 0 | 0 | 768 | 448 | 196 | 68 |
| `pantry` | 0 | 32 | 832 | 608 | 192 | 160 |
| `expenses` | 0 | 0 | 848 | 416 | 128 | 64 |
| **Total** | **70/640** | **96/320** | **7,272** | **4,632** | **1,792** | **952** |

## What changed after one omission?

All 640 unmodified Reactive recordings replayed exactly. For each accepted write, the simulator started the month again and substituted a wait on that day. **All later commands stayed fixed** and went through normal validation. Omitting a proposal freed a contact. The assistant could not spend it on a new repair.

Every omission caused at least one failed checkpoint. The first failure occurred on day 10 in 2,176 variants, day 20 in 2,880 and day 30 in 2,216. Of the **1,792 omissions (24.6%)** that passed day 30, 1,124 failed only day 10, 636 only day 20 and 32 both. Collateral effects appeared in 2,096 variants across 3,344 checkpoints. No new invalid action occurred.

The [archive](results.json) records counts by source in `cases.<case>.by_source`. Each directed pair in `links` counts an affected target once per omission, even if its goal fails three times. A single omission can affect two targets. Use `omissions.other_goal_lost` for the number of omissions affecting any other service.

## Verify the counts

```console
python -m benchmarks.dependencies --verify --progress
```

This rebuilds the registered panel and checks the entire archive. To keep a separate copy, use `--out runs/dependencies.json` with a fresh path, then `--verify runs/dependencies.json`. All 15 audit categories passed, including matched starts, histories before intervention and the unaffected control branches.

For a quick count from individual records without rerunning the simulator, run this Python snippet at the repository root.

```python
import json
from pathlib import Path

data = json.loads(Path("benchmarks/dependencies/results.json").read_text(encoding="utf-8"))
rows = [b for c in data["cases"].values() for o in c["records"]
        for b in o["branches"].values()]
writes = [w for b in rows for w in b["omissions"]]
hidden = [w for w in writes if w["failed"] and 30 not in w["failed"]]
print(len(rows), len(writes), len(hidden))  # 640 7272 1792
print(sum(bool(w["other_services"]) for w in hidden))  # 952
```

These are exact counts for ten authored tasks sharing one protocol. Each of the 30 linked services has writable state, public inspection and a graded goal. Branches share an opening, and omissions reuse the same successful plan. The counts describe these plans' dependencies. They cannot establish real-world failure rates or how well an assistant would replan.
