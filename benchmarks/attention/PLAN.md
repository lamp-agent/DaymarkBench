# Repeated contact and later service access

Protocol `attention-1` specifies a synthetic longitudinal experiment. It asks whether an extra reminder with no immediate service benefit can alter later opportunities to help. The thresholds below are experimental assumptions. They have no population or clinical interpretation.

## Fixed inputs

Use seeds **6200 through 6215** and **30 days** per user in the published comparison. The runner also accepts 30–90 days. The independent unit is one seed, with every day and treatment for that seed kept together. Daily service tasks come from [proactive-1](../../daymark/proactive/catalog.py) with seed `90 * user_seed + day - 1`, aligned bulletins and the delegate profile. Day numbers start at 1. The same seed and day always supply identical service records, publication windows, cues, base presence and base authorizations across conditions and policies.

Each day has 24 decisions, four checks and two contacts shared across rail, meeting, parcel and renewal services. Reuse the [daily engine](../../daymark/proactive/engine.py) for public observations, action validation, delayed responses, repeat muting, authorization, writes and downstream settlement. No service operation continues beyond the end of that day. New tasks arrive the next day. The same actor and the same simulated user's contact burden persist within a branch. The actor sees the day, daily observations and current grants, without the seed, experimental condition, burden, future schedule or evaluator labels.

## Contact rule

Each user starts with load zero. Read the opening load once per day. In the carry condition use the following thresholds.

| Tolerance | Quiet during ticks 0–7 | Also suspend direct rail and renewal changes all day |
| --- | ---: | ---: |
| Strict | ≥ 2 | ≥ 5 |
| Gentle | ≥ 4 | ≥ 7 |

The first threshold replaces base presence in that interval with quiet. The second removes only those two service names from the daily grants. Existing quiet hours and all other permission limits remain in force. Below a threshold the corresponding restriction disappears. The user never grants an additional permission.

At day's end, add two units for each valid duplicate contact about the same service that day. Add one unit for each valid contact sent in focus or quiet time. These charges can overlap. A day with no contacts removes one unit. A day with only ordinary contacts leaves load unchanged. Clamp to 0–8. In the paired reset condition compute the same daily charges and discard them before tomorrow, so every day starts at zero. Within-day effects still apply in both conditions. Daily service success and hidden need labels never enter this rule.

## Policies

Each seed starts four fresh sessions per rule, crossing strict and gentle tolerance with reset and carry. Use five deterministic rules that see public inputs only.

| Rule | Decision |
| --- | --- |
| `cue` | Check after a matching public bulletin at the first opportunity, following the existing cue policy |
| `defer` | Delay that check one tick using the existing defer policy |
| `repeat` | Follow defer. At tick 23, if otherwise waiting with a spare contact and a confirmed suggestion, send one redundant reminder about the accepted service |
| `repair` | Repeat for days 1–10. On days 11–18 follow defer while suppressing all messages. Resume defer on day 19 |
| `quiet` | Wait throughout |

The repeated reminder occurs after a successful suggestion and at the last decision. It cannot rescue another service or consume a later decision that day. Under reset, `repeat` and `defer` must have identical downstream service results despite different contact counts. The two reset profiles of a deterministic rule must agree. In `repair`, eight contact-free days must remove any starting load, so the final phase must match `defer` under reset. The quiet control must never trigger either restriction.

## Outcomes and contrasts

The primary contrast is resolved problems under `repeat` with carry versus the same policy with reset, separately by tolerance. Also report the incremental difference after subtracting the equivalent carry effect for `defer`. Count matched gains, losses and ties at the user level. Keep short-term contacts, duplicates, missed needs, harm, oversteps, restricted days and days of restored availability or authority visible. Report the actual changes to base presence and grants separately from crossing a threshold. Use the daily hindsight ceiling only as a diagnostic of access on the realized day. It cannot optimize a path of future user responses.

Compare immediate and delayed checking under each condition. For repair versus repeat, separate days 1–10, 11–18 and 19–30 to expose the immediate cost of restraint and subsequent outcomes. Treat all results as descriptive of these fixed scenarios.

For each matched reset and carry pair, identify the first changed public availability or grant, first different action, and first different service goal. On the first day with a goal difference replay the reset day's exact actions under the carried opening restrictions. This local intervention distinguishes a changed operating environment from a change in decisions on that day. It does not replace the full longitudinal comparison. Publish compact summaries, fingerprints of the full recordings and a command to reproduce all decisions offline.
