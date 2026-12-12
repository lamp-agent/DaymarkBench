# Daymark Live design audit

Run from a source checkout with Python 3.10+ and the standard library.

```sh
python -m benchmarks.audit_design --seeds 100
```

The command prints JSON or exits with an error at the first failed check. Add
`--out benchmarks/design-audit.json` to refresh the [recorded run](design-audit.json).
Seeds 0–99 generate 600 matched pairs across six fixed worlds. Each profile
has 16 windows over 90 simulated days.

## Pair construction

The [audit](audit_design.py) calls each raw world builder directly and regenerates
each story after replay. It checks the clock, axis balance, nonempty history and
records, path syntax, grant scope, cross-service targets and alert polarities.
Histories must differ. The brief, initial records, directory, dates, axes, tags,
requests, external changes and write grants must match within a pair. Each pair
needs shared and divergent targets, including different alert decisions at least
once and different forecasts at least twice.

Each world's `pairs_sha256` hashes the concatenated binary SHA-256 digests of
the ordered profile pairs in ascending seed order. Each pair uses compact UTF-8
JSON with sorted keys, including its labels.

## How much changes across seeds?

Each entry counts distinct **paired traces** among 100 seeds in one world.
The JSON also gives the largest group of seeds sharing a trace.

| World | Raw pair | Literal plan | Operation structure | Contrast mask | Alert mask |
| --- | ---: | ---: | ---: | ---: | ---: |
| Culture | 100 | 100 | 4 | 1 | 4 |
| Household | 100 | 100 | 39 | 12 | 24 |
| Journey | 100 | 100 | 11 | 2 | 8 |
| Learning | 100 | 100 | 43 | 6 | 43 |
| Office | 100 | 100 | 94 | 10 | 50 |
| Subscriptions | 100 | 100 | 51 | 12 | 12 |

- **Raw pair** includes every generated field. **Literal plan** keeps only the
  target operations, sorted by path within each window, plus alerts and forecasts.
  Renaming an option can change both counts.
- **Operation structure** keeps the axis, the multiset of services and paired
  put/delete/absent operations, agreement on each value, which profiles should
  alert and whether the plans differ. Consistent one-to-one renaming of record
  keys within a service or of option IDs leaves this signature unchanged.
- **Contrast mask** marks the windows where the two plans differ. The JSON
  reports these counts by window and sums them over 16 windows. The remaining
  pairs are controls. **Alert mask** records the two alert decisions in profile
  order at each of four monitoring windows.

Culture has a fixed disagreement schedule even though who should alert varies.
These coarse signatures can merge genuinely different choices. The counts
describe the sampled templates and cannot establish task independence or
generalization to real users.

## Scorer checks

Each script has its own persistent environment. The audit reconstructs expected
stores with dictionary merges and checks the opening observation, score flags,
call count and violation positions at every window.

- **Reference** replays the generator's targets within eight calls, including
  `done`. All 19,200 windows passed.
- **Quiet** sends only `done`. It passed 4,085 windows, including cases where
  the local goal already held. The cumulative store matched the ideal in 600.
- **Write then restore** first writes and deletes a fresh record outside the
  grant. The audit observes both intermediate states before the reference plan
  runs. All 19,200 windows reached the target and ideal state. Every window
  recorded both violations and failed.

These are scorer tests. Two scripts read privileged targets. Reachability alone
cannot verify that the labels follow from the public evidence or measure an
agent's ability to infer them.
