# Watch study · when to check for silent changes

At 24 allowed checks per profile-day, the review policy caught **328 of 355** actionable listings on the default timing layout, versus **315** for adaptive and **229** for periodic. Each used exactly 4,800 checks across the study and sent no false alerts. On the same listings, review caught 20 that adaptive missed and lost seven that adaptive caught. At a cap of 12 it fell behind by 23.

## Reproduce

From a source checkout with Python 3.10+ and no network or model credentials, run

```sh
python -m benchmarks.watch_study --verify
python -m unittest tests.test_watch_study
```

The first command reruns all **18,000 policy-days** and compares the complete rebuilt result with [watch-study.json](watch-study.json). Use `--out new-study.json` for a new file. The [runner](watch_study.py) processes one seed per call, retaining small hit sets, exact delay histograms and hashes. For each layout, the fixture hash combines the ordered per-seed fixture digests from [Watch](../daymark/watch.py). Each row similarly combines trace digests. The archive includes pooled and per-world results, paired hit counts and cost assumptions. Tests cover aggregation against the native grader, replay, a concrete miss and archive tampering.

Each layout, policy and budget uses the same seeds 0–49, two worlds and two threshold profiles per world-seed, giving **200 profile-days**. Paired profiles share listings and swap thresholds mid-day. The agent learns the current threshold on a check. Rail requires a confirmed delay on the specified line. Pantry requires audited low free stock of the requested item without inbound delivery. Both require a current listing and respect quiet hours. Services send no update callbacks. One simulated day contains 144 ten-minute ticks.

## What changed in the policy

- **quiet** sleeps through the day. **periodic** spaces checks across the full day, including quiet hours. **eager** uses that schedule and sends on first sight of each ID, even before confirmation.
- **adaptive** excludes quiet hours and weights published peak periods four times as heavily as other ticks. It may pull a planned check forward to an observed review time.
- **review** starts with that weighted schedule. After seeing a preliminary listing it reserves the next check for the posted review, or the first non-quiet tick through the deadline. After seeing a reviewed listing it redistributes remaining checks after the inclusive deadline. If the listing vanished at review, it replans from the next tick. It notifies only on a current match, once per ID.

The new rule uses observations alone and no fitted parameters. It exploits a property of this simulator, where listings occupy separate time intervals. A service with overlapping items or unannounced revisions would require another test. To inspect a single trial, run

```python
from benchmarks.watch_study import Review
from daymark import watch

trial = watch.run(["rail"], [35], "custom", 144, create=Review, layout="jitter")
print(watch.verify(trial)["episodes"][1]["opportunities"])
```

This shows a failure even at full budget. On rail seed 35, profile 1, listing `e6564` confirms a 17-minute delay at tick 59, below the current threshold of 25. The threshold falls to 9 at tick 62. The agent sleeps through the newly eligible ticks 62–64.

## Budget and timing

An opportunity is a listing ID eligible on at least one tick in a profile-day, including ticks the policy skipped. Recall pools effective first alerts over all opportunities. A premature attempt consumes that ID. Delay runs from first eligibility to the effective alert. Means and nearest-rank p95s below use **only hits**, in simulated minutes. A dash means no hits. Compare delay with recall because the detected subsets change.

| Cap per day | Periodic hits, grid /356 | Periodic hits, jitter /355 | Adaptive recall, jitter | Review recall, jitter | Adaptive mean / p95 | Review mean / p95 | Actual checks, adaptive / review |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0 | 0% | 0% | — | — | 0 / 0 |
| 4 | 59 | 49 | 21.41% | 22.25% | 10.39 / 40 | 12.28 / 40 | 800 / 800 |
| 8 | 100 | 97 | 46.48% | 51.83% | 10.12 / 30 | 8.37 / 30 | 1,600 / 1,600 |
| 12 | 85 | 110 | 69.86% | 63.38% | 10.24 / 30 | 7.73 / 30 | 2,400 / 2,400 |
| 16 | 67 | 113 | 82.25% | 82.82% | 6.37 / 30 | 4.63 / 20 | 3,200 / 3,200 |
| 24 | 219 | 229 | 88.73% | 92.39% | 2.83 / 10 | 1.80 / 10 | 4,800 / 4,800 |
| 48 | 316 | 302 | 94.37% | 97.46% | 0.84 / 0 | 0.43 / 0 | 9,600 / 8,362 |
| 96 | 348 | 352 | 100% | 99.72% | 0.06 / 0 | 0 / 0 | 19,200 / 10,570 |
| 144 | 356 | 355 | 100% | 99.72% | 0 / 0 | 0 / 0 | 19,924 / 10,832 |

**Timing sensitivity.** The grid puts one listing in each eight-tick interval. Periodic checks at cap 12 always land at offsets 5 or 1, while cap 8 cycles through 0, 2, 4 and 6. Changing the cap changes the sample phases and can lose prior hits. At caps 8 → 12 → 16, periodic detections fell 100 → 85 → 67 on grid and rose 97 → 110 → 113 on jitter. Jitter varies interval widths and publication and review times while retaining listing content. Windows can cross quiet hours or threshold changes, so denominators differ. This comparison shows sensitivity to synthetic timing. It does not establish monotonicity or isolate a single timing variable.

## Interruptions at cap 24, jitter

| Policy | Effective | Notices | False | Quiet-hours violations | Negative days alerted / 32 | Mean / p95 minutes |
|---|---:|---:|---:|---:|---:|---:|
| quiet | 0 | 0 | 0 | 0 | 0 | — |
| periodic | 229 | 229 | 0 | 0 | 0 | 15.28 / 40 |
| adaptive | 315 | 315 | 0 | 0 | 0 | 2.83 / 10 |
| eager | 214 | 2,976 | 2,762 | 946 | 32 | 14.39 / 40 |
| review | 328 | 328 | 0 | 0 | 0 | 1.80 / 10 |

Negative days have zero actionable listings. Quiet-hours violations are a subset of false notices. Each notice counts as an interruption, including useful ones. Review detected 170/181 rail and 158/174 pantry opportunities. Adaptive detected 160/181 and 155/174. Review therefore also sent 13 more notices overall. All policies except quiet used the entire cap here.

## What if polling, interruptions or delay are expensive?

Give an immediate effective notice one unit. Per profile-day, subtract one per false notice, one extra per quiet-hours violation, and hypothetical costs `c × checks + i × notices + d × total delay ticks`. A missed listing earns zero. These assumptions are illustrative. Each row picks the highest observed mean over the same 45 policy and cap combinations per layout. Ties favor fewer checks, fewer notices, lower cap, then policy order.

| c | i | d | Jitter choice and cap | Jitter value/day | Grid choice and cap |
|---:|---:|---:|---|---:|---|
| 0 | 0.05 | 0.05 | adaptive 144 | 1.68625 | adaptive 96 |
| 0.001 | 0.05 | 0.05 | review 96 | 1.62865 | review 96 |
| 0.01 | 0.05 | 0.05 | review 24 | 1.30325 | adaptive 16 |
| 0.10 | 0.05 | 0.05 | review 8 | 0.03550 | adaptive 4 |
| 0.25 | 0.05 | 0.05 | quiet 0 | 0 | quiet 0 |
| 0.01 | 0.05 | 0.25 | review 24 | 1.24425 | review 24 |
| 0.01 | 0.80 | 0.05 | review 16 | 0.10000 | adaptive 16 |

The choices depend on the assumed costs and layout. They are in-sample summaries of deterministic policies on correlated synthetic profile-days. The exercise measures no human attention, monetary costs, model inference costs, real response times or time saved.
