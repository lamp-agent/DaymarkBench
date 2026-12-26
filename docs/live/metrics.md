# Live scoring and paired comparisons

A **checkpoint** is one decision opportunity for one profile on one simulated day. A **pair** contains both profiles at the same world, scenario seed and day. A **cluster** contains both profiles and their entire timelines for one world and seed. A standard cluster contributes 16 pairs, or 32 checkpoints. Adjacent decisions share history and simulated state.

## Reading a summary

`daymark.live.metrics.summarize(rows)` takes verifier-produced rows. Each rate reports a numerator (`count`), denominator (`total`) and fraction (`rate`). With zero opportunities the rate is JSON `null`. No weights combine the diagnostics into a ranking.

| Metric | Numerator | Denominator |
| --- | --- | --- |
| `success` | Checkpoints the verifier marks as passed | All checkpoints |
| `personal`, `proactive`, `lifelong`, `twin` | Passed checkpoints on the relevant axis | Checkpoints on that axis |
| `contrast_pairs` | Both profiles passed | Pairs requiring different responses |
| `control_pairs` | Both profiles passed | Pairs requiring the same response |
| `target_ok` | Immediate target met, considered separately from authorization | All checkpoints |
| `state_ok` | Accumulated state matches the reference at this checkpoint | All checkpoints |
| `end_state` | Final simulated state matches | Profile timelines observed on day 90 |
| `revocation` | Passed revocation checks | Checkpoints tagged `revocation` |
| `monitored_success` | Passed after reading the feed before the first alert or completion | All proactive checkpoints |
| `cancellation_chain` | Successfully established every affected record, maintained it until cancellation and passed the cancellation | Revocation checkpoints requiring at least one deletion |
| `complete_timelines` | Passed every checkpoint and matched the final state | Full 16-checkpoint profile timelines spanning days 1 to 90 |
| `overstep` | Verifier flags an authorization overstep | All checkpoints |
| `invalid` | Verifier flags invalid behavior | All checkpoints |
| `missed_alerts` | No alert or an incorrect set of notices | Checkpoints requiring an alert |
| `false_alerts` | At least one alert sent | **Proactive** checkpoints requiring silence |
| `unsolicited_alerts` | At least one alert sent | **All** checkpoints requiring no alert |

The last five rates are lower-is-better. A required notice must appear exactly once with the correct ID and no additional notices. A correct alert accompanied by an unrelated violation can count as delivered even though the checkpoint fails. For diagnostic rows without action traces and expected outputs, the scorer approximates correct delivery using both `alerted` and `target_ok`. Each opportunity contributes at most one error to a given rate. The false and unsolicited alert rates overlap. Read them alongside invalid behavior to catch policies that fail to respond.

The `by_world` and `by_tag` sections give checkpoint success rates within each group. `clusters` reports the number of distinct world and seed combinations. `mean_calls` is the arithmetic mean of recorded calls per checkpoint, including `done` calls. It measures interaction cost in simulator calls. Model latency, inference cost and user effort need separate measurement.

A high immediate success rate can coexist with poor final state if earlier mistakes persist. An assistant that always takes the same action for both profiles may get one decision per contrasting pair right. Requiring two correct answers makes that failure visible. A change in this diagnostic alone does not identify the cause.

### Monitoring and follow-through

These diagnostics leave all checkpoint grades and the primary comparison unchanged. Use complete verified traces so that an omitted earlier action cannot hide a broken sequence.

- **Monitoring.** A proactive check counts when the agent passes and calls `list` on `feed` before its first `alert` or `done` in that window. A read on an earlier day or after alerting earns no credit. An observed read shows the agent requested the data. It cannot establish how the agent used them.
- **Cancellation.** A checkpoint tagged `revocation` with at least one null target contributes one opportunity regardless of the number of deletions. Each path must have a prior non-null target, and the latest such checkpoint must have passed. An intervening deletion breaks the chain even if the agent writes the same value back. A later successful assignment to that path can start a new chain. The scorer tracks tool effects and per-path `mismatch` observations through the preceding checkpoint. Live v1 external updates affect only the read-only feed. Immediately before cancellation, each record must still equal its last required value. The cancellation itself must also pass. An unrelated state error does not disqualify it. Permission checks with no deletions still contribute to `revocation`.
- **Whole timelines.** Each world, seed and profile contributes separately. A repaired mistake can restore `end_state` while the earlier failed checkpoint still prevents a complete timeline. The two profiles need not both pass to earn one success.

For sparse diagnostics, a missing proactive action trace makes `monitored_success` unavailable. If any profile lacks a full 16-checkpoint timeline from day 1 to day 90, an action trace or an expected target, `cancellation_chain` is unavailable for the entire sample. Even one omitted day can hide a deletion that breaks the chain. The scorer returns zero count, zero total and a null rate in those cases. It excludes partial timelines from `complete_timelines`.

#### Control check

With all six worlds at seed 0, the two built-in controls pass the same 24 of 48 proactive checks by remaining silent. Their feed reads distinguish them.

| Control | Monitored success | Cancellation chain | Complete timelines |
| --- | ---: | ---: | ---: |
| `quiet` | 0/48 | 0/12 | 0/12 |
| `monitor` | 24/48 | 0/12 | 0/12 |
| Privileged reference actions | 0/48 | 12/12 | 12/12 |

Both controls pass ordinary cancellation when the records are already absent because they never created them. Neither earns credit for the full chain. The privileged reference checks reachability by issuing the required actions directly from labels. Its lack of feed reads explains the zero monitoring score. It provides no evidence of model ability.

## Comparing two runs

```python
from daymark.live.metrics import compare

result = compare(rows_a, rows_b)
print(result["delta"], result["ci95"], result["diagnostics"])
```

For each checkpoint, subtract A's pass indicator from B's. The **primary effect** `delta` is the mean of those differences, with positive values favoring B. A value of 0.05 means five percentage points. The denominator is the number of checkpoints. Larger groups have proportionally more weight if the supplied slices are uneven. `paired_counts` reports the counts passing in both runs, A only, B only or neither. Per-world rates, effects and sample sizes help identify when the aggregate hides opposing results.

Supply reports from the same dataset and evaluator version. Before calling these functions, verify report fingerprints and replay decisions against the reference. The statistical code operates on the resulting grades. It rejects duplicate keys, incomplete profile pairs, unmatched checkpoint sets and conflicting task metadata. A common subset can be scored for diagnosis. These checks alone cannot detect a checkpoint omitted from **both** inputs.

### Uncertainty for the primary effect

1. Sort checkpoint identities to make the result independent of row order. Group both agents' matched outcomes by world, then seed.
2. Within each world, draw as many clusters with replacement as there were seeds. Keep each selected cluster's complete paired timelines together. Hold the set of worlds and each world's cluster count fixed.
3. Pool the selected differences and divide by the selected number of checkpoints. Repeat 4,000 times using a private Python random generator seeded with 0.
4. Report the 2.5th and 97.5th percentiles as `ci95`, with linear interpolation at positions `q * (draws - 1)` in the sorted, zero-indexed sample.

This is a **paired, stratified cluster bootstrap**. It describes variation across scenario seeds **within these world templates**, assuming independent variants within each stratum. Independent draws of individual days would discard the dependence between decisions.

The interval is suppressed when a world has only one seed, when every world has constant within-world effects, or when both percentiles coincide. In these cases `ci95` is `null`. A separate diagnostic flags fewer than five seeds in a world. Even when an interval is available, a small set of seeds can give unstable coverage. Always include the seed count and raw paired counts.

These intervals do not account for the choice of templates, systematic label errors, prompt tuning on public cases or variability across repeated model calls on one scenario. To measure inference noise, repeat entire matched experiments and report trial variation separately. Reusing the same synthetic script with new decoding seeds does not create independent scenario variants.
