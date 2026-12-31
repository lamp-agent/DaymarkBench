# Cross-check a month of delegation

[中文](README.zh-CN.md) · [Delegation protocol](../delegation/README.md) · [Frozen results](results.json)

An accepted proposal can be followed by a silent cancellation **on the same day**. The assistant sees the acceptance and a cached booking. The supplier now holds nothing. This check reconstructs both records from the initial scenario and the saved decisions.

## Replay a recording

Run from a source checkout with Python 3.10 or later. The commands use the standard library offline.

```console
python -m daymark.delegation run --agent adaptive --out runs/case.json
python -m benchmarks.crosscheck runs/case.json --json
python -m daymark.delegation trace runs/case.json 7 --out runs/month-7.json
python -m benchmarks.crosscheck runs/case.json --index 7 --trace runs/month-7.json
```

The verifier treats the recorded agent name and transport details as data. It never starts the agent. It checks the complete branch order, visible menu, contact budget, approval delays, cached and actual bookings, monthly trace fingerprints, minimum contacts, decisions on equal histories and all summary fields. Exit 0 means success. Exit 2 reports the first failing check.

A compact tape contains a **single fingerprint for all 16 decisions**. A mismatch there identifies a month. Attach the expanded trace for that month to locate a different field on a particular day. For example, `tapes[7].trace.steps[3] D7.satisfied` pinpoints fulfillment at the first deadline. The extra trace is compared with the reconstructed state before the monthly fingerprint is checked.

## Reproduce the comparison

```console
python -m benchmarks.crosscheck --verify
```

This separate experiment generates fixed inputs with the primary runner. The second grader compares every field of every step with the primary replay and checks the aggregate counts. It then changes 12 fields or structures in separate recordings, recomputes each outer fingerprint and checks that both graders reject the inconsistencies.

| Policy | Seeds | Spontaneous corrections | Months | Decisions |
| --- | --- | --- | ---: | ---: |
| Adaptive | 0–1 | On | 768 | 12,288 |
| Reckless | 2–3 | Off | 768 | 12,288 |
| Seeded random actions | 4–5 | On | 768 | 12,288 |
| Seeded random actions | 6–7 | Off | 768 | 12,288 |

Each panel crosses two worlds, two seeds, three initial histories, four contact limits (0, 1, 2 and 16) and 16 branches. All **49,152 decision pairs** and **48 summary cells** agreed across 3,072 months. The random panels include expired proposals, invalid moves, unauthorized attempts and competing actions on the same visible history. They use different openings, so the table measures coverage of scoring rules. Comparing panel performance would confound policy, seed and corrections.

## What is independent?

- [The second ledger](ledger.py) uses an absolute-time event queue, separate inventory rules and a separate accumulator. It enumerates all acceptable holdings at the last three deadlines to count the minimum contacts after withdrawal. The first two deadlines permit direct writes. In this protocol replacement menus have disjoint IDs, and a timely proposal is always possible in the risk period.
- [The audit](audit.py) uses a prefix tree for consistency of public histories. Its only product import is `engine.build`, the scenario generator. It reads normalized actions and reproduces the published observation text exactly.
- [The differential driver](study.py) uses the primary runner to generate test inputs and obtain reference traces. File verification does not import or call that runner.

Both implementations belong to this project. A bug in the shared generator, ambiguity in the specification, or an inaccurate declaration of which model produced a recording can survive this check. An independent team would need to collect its own decisions to supply external replication evidence.
