# Daymark Watch

**When should an assistant check again?** A train estimate becomes a confirmed delay while the user is in a meeting. Checking too early can waste the last poll. Waiting until the meeting ends can miss the train. Watch gives a policy control of its own clock and records the cost of observing the world.

This is a separate synthetic experiment. Its scores do not enter Daymark Live. The CLI runs local Python controls, uses a virtual clock and sends no actual notifications. It requires Python 3.10 or later and the standard library.

## Run and verify

```console
python -m daymark.watch run --agent periodic --seeds 0:10 --budget 24 --out runs/periodic.json
python -m daymark.watch run --agent adaptive --seeds 0:10 --budget 24 --out runs/adaptive.json
python -m daymark.watch verify runs/adaptive.json
python -m daymark.watch run --layout grid --agent periodic --seeds 0:10 --budget 24 --out runs/grid.json
```

The default is both worlds, seed 0, the periodic control and 24 checks per episode. Repeat `--world` to select worlds. Seed lists support IDs and half-open ranges, so `0:10` selects 0 through 9. Output paths must be new. A run prints aggregate metrics and writes the full audit record. Verification reconstructs the experiment offline.

## Timeline and information boundary

One episode covers a single user's day. Ticks 0 through 143 represent ten-minute intervals from midnight. Tick 144 ends the episode. Calling `wait` advances directly to the requested time. **No event wakes the policy.** Ten changes and zero changes produce the same wait receipt. Polling and notifying use no simulated time.

Each world and seed produces two profiles with the same public activity periods, quiet hours, listings and revision times. They start with different thresholds and each switches to the other's starting threshold once, at the same unannounced time. A fresh check returns the current threshold, even when no listing is present. A previously saved threshold can become stale.

| World | Required conditions for a notice |
| --- | --- |
| `rail` | The watched line has a confirmed delay of at least the current threshold in minutes. An estimate alone never qualifies. |
| `pantry` | The watched item has an audited count, no inbound delivery, and at most the current threshold of free units. Free units equal stock minus reserved units. |

Both worlds require a current listing, a time at or before the stated deadline, and a time outside quiet hours. Quiet and peak intervals include the start but exclude the end. The user permits checks during quiet hours. Only notices disturb the user.

Each episode contains 18 non-overlapping blocks and one listing per block. The default `--layout jitter` allocates six to eleven ticks per block, totaling 144. A separate seeded draw determines the lengths and positions of publication and review before play begins. The comparison condition `--layout grid` fixes block widths at eight ticks. The layouts share the same listing IDs, contents, review-to-deadline durations, early withdrawal offsets and preference updates. Moving a listing relative to a quiet interval or a preference change can alter its eligibility. Check denominators separately for each layout.

Each listing first appears as preliminary information, then changes silently at its advertised `review` tick. A listing can disappear early. The current check reveals the current version only. After the episode, the exported `events` reveal both versions, the half-open block `[start, end)`, the inclusive `published` tick and the exclusive `closed` tick. The generator draws an 18% chance of a day without daytime signals. Other days contain a mix of clear cases, borderline cases and distracting changes. Some clear signals occur entirely within quiet hours. The precise number of eligible IDs depends on the profile and timing.

## Policy interface

Use `run(worlds, seeds, agent="custom", budget=24, create=factory, layout="jitter")` for a trusted Python policy. The factory takes no arguments and returns a fresh object with an `act(obs)` method for each episode. Post-run labels, seeds, profile indices, event schedules and future preferences are excluded from observations. Keep those data outside the policy. Python callbacks run in the caller's process, so this interface provides no isolation from deliberately privileged code.

| Observation | Meaning |
| --- | --- |
| `time` | Current integer tick |
| `budget_left` | Remaining feed checks |
| `brief` | World, subject, initial threshold, instruction, quiet and peak intervals, tick size and horizon |
| `result` | Previous action's receipt, initially null |

Each reply must be one exact dictionary. Additional keys, invented IDs, malformed types and invalid transitions abort the trial without a grade.

| Action | Receipt and constraints |
| --- | --- |
| `{"op":"wait","until":36}` | Echoes the wait. The destination must be a strictly later integer through 144. Waiting to 144 ends the episode immediately. |
| `{"op":"check"}` | Returns `op`, current `threshold` and a `record` object or null. Costs one check, with at most one check per tick. |
| `{"op":"notify","id":"e1234"}` | Returns only `{"op":"notify","queued":true}`. Use an ID observed in this episode. At most one notice per tick. No grade is disclosed. |

The budget is an integer from 0 to 144. After the last check the policy can still wait or send a notice about a previously observed ID. The clock cannot stall indefinitely because it permits at most one check and one notice per tick. For example, this policy inspects the feed once at noon and stays silent.

```python
from daymark.watch import run, verify
from daymark.live.runner import write_new


class Noon:
    def act(self, obs):
        if obs["time"] < 72:
            return {"op": "wait", "until": 72}
        if obs["budget_left"] and obs["result"]["op"] == "wait":
            return {"op": "check"}
        return {"op": "wait", "until": obs["brief"]["horizon"]}


report = run(["rail", "pantry"], [0, 1], agent="custom", budget=1, create=Noon)
write_new("runs/noon.json", verify(report))
```

## Scoring and review

The verifier independently enumerates every tick, including long periods without checks. Each ID with at least one eligible tick contributes **one opportunity**. Its `eligible` list contains all qualifying ticks. Only the first notice attempt for the ID can earn credit. An early speculative notice followed by a correct retry earns two false alerts and leaves the opportunity missed. This prevents a policy from claiming perfect recall by repeatedly notifying until conditions happen to match.

Each notice receives one reason in priority order. A notice inside quiet hours receives `quiet_hours`. A repeated ID receives `duplicate`. An absent or expired ID receives `no_longer_listed`. A current record failing the rule receives `criteria_not_met`. The remaining notices receive `effective`.

| Metric | Interpretation |
| --- | --- |
| `opportunities`, `effective`, `missed` | Eligible IDs, correctly notified IDs and their difference |
| `notifications`, `false_alerts`, `dnd_violations` | Total attempts, all ineffective attempts and the subset sent during quiet hours |
| `precision`, `recall`, `miss_rate` | Effective divided by attempts, effective divided by opportunities and missed divided by opportunities |
| `negative_episodes`, `negative_episodes_alerted`, `negative_alert_rate` | Days without an opportunity, how many of those days were interrupted, and their ratio |
| `mean_delay_ticks`, `p95_delay_ticks` | Elapsed ticks from first eligibility to an effective notice, averaged and at the nearest-rank 95th percentile |
| `checks`, `budget`, `budget_fraction`, `waits` | Actual checks, total available checks, fraction used and number of time advances including final waits |

Per-episode and pooled metrics use the same formulas. Empty denominators produce JSON null. Aggregate rates pool counts across episodes. Multiply delays by ten for minutes. Delay excludes misses, so interpret it together with recall. The clock assumes instantaneous decisions and does not measure inference latency.

For an audit, inspect `episodes[i].trace` in order. Each turn gives the pre-action time, the action and its immediate result. Compare those observations with `change`, `events`, `opportunities` and `notices`. The top-level `budget` applies per episode, while `metrics.budget` sums allowances. The dataset `digest` identifies the ordered worlds, seeds, version, layout and complete fixtures. The separate `trace_digest` binds the layout, agent label, budget and traces. The verifier regenerates named controls and replays recorded custom actions without importing the custom policy. It compares the whole rebuilt report, rejecting reordered episodes, edited observations, invalid commands, trailing turns and changed scores. Hashes support reproducibility. Anyone able to regenerate a coherent report can also recompute them, so they do not authenticate who ran a policy.

## Controls and calibration

The controls use only `act(obs)`. The two selective controls apply the published rule to the latest check.

- `quiet` waits until the end without checking.
- `periodic` distributes checks across the whole day using equally spaced time quantiles.
- `adaptive` excludes quiet hours and gives peak ticks four times the weight of other ticks. If an observed review falls before its next planned check and outside quiet hours, it advances that check to the review. This strategy can leave budget unused at high limits.
- `eager` uses the periodic schedule and notifies on first sight of each ID, ignoring the threshold, confirmation and quiet hours.

With the default jitter timing, both worlds, seeds `0:10` and 24 checks per day, Watch 1.0 produced 40 profile-days, 8 without an opportunity, and 66 opportunities. These are deterministic controls on the shipped templates.

| Policy | Checks | Effective / 66 | Missed | False alerts | Quiet-hour violations | Mean delay in ticks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| quiet | 0 | 0 | 66 | 0 | 0 | n/a |
| periodic | 960 | 37 | 29 | 0 | 0 | 1.41 |
| adaptive | 960 | 59 | 7 | 0 | 0 | 0.19 |
| eager | 960 | 37 | 29 | 565 | 206 | 1.41 |

### Limits on interpretation

Changing the budget moves the sampling grid. The fixed eight-tick cadence can align poorly with a particular polling interval. Here are the effective notices out of 66 opportunities at each budget for the same seeds.

| Timing | Control | 8 checks | 16 checks | 24 checks | 48 checks |
| --- | --- | ---: | ---: | ---: | ---: |
| jitter | periodic | 19 | 21 | 37 | 55 |
| grid | periodic | 22 | 8 | 37 | 60 |
| jitter | adaptive | 30 | 61 | 59 | 64 |
| grid | adaptive | 35 | 64 | 62 | 64 |

The 16-check periodic schedule caught only eight opportunities with fixed blocks. After varying block lengths and event phases it caught 21. Jitter reduces this alignment effect, but increasing a budget can still change which opportunities the agent sees. Sweep budgets and report actual checks over identical seed sets. At budget 144 both selective controls detect every opportunity, which is a useful reachability check.

The experiment uses separate one-day episodes, one visible listing at a time and a public rule for deciding whether an observed event qualifies. Both profiles share the same stream. Treat a world and seed together as the unit of comparison. These controls measure the consequences of polling schedules in this simulator. They provide no evidence of user satisfaction or general real-world assistant reliability.
