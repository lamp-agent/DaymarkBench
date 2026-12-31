# What can a redundant reminder cost tomorrow?

[简体中文](README.zh-CN.md) · [Study plan](PLAN.md) · [Results](results.json) · [Contact rule](../../daymark/attention/engine.py) · [Policies](../../daymark/attention/controls.py)

The user has already approved a train change. An assistant sends one more reminder at the end of the day. It cannot improve that day's booking. If repeated messages reduce tomorrow's availability, the same assistant can miss the last chance to fix a meeting.

`attention-1` follows one synthetic user and one assistant for 30–90 days. Each day brings new rail, meeting, delivery and subscription tasks from [proactive-1](../proactive/README.md). A single actor stays active across days. The experiment changes when the simulated user will respond and which services still permit direct changes. These rules are testable assumptions about a simulation. They do not estimate how real users behave.

## Replay the first missed meeting

Use Python 3.10 or newer in a source checkout. These commands run offline. Choose a new path for each output.

```console
python -m daymark.attention demo
python -m daymark.attention run --agent repeat --seed 6212 --out runs/attention.json
python -m daymark.attention verify runs/attention.json
python -m daymark.attention trace runs/attention.json 1 --day 1 --out runs/rail.json
python -m daymark.attention trace runs/attention.json 1 --out runs/meeting.json
```

User 6212 produced the earliest difference in service success under the strict repeated-contact rule. The two branches start with the same requests, permissions, service releases and calendar.

| Time | What happened |
| --- | --- |
| Day 1, tick 16 | A rail suggestion arrives during focus time. The user approves it. This contact adds one unit of load. |
| Day 1, tick 23 | The assistant reminds the user about the same train. That duplicate adds two units. Both branches finish with the same ticket. |
| Day 2, tick 0 | The reset branch opens at zero. The carry branch opens at three, making ticks 0 through 7 quiet for a strict user. |
| Day 2, tick 7 | A meeting needs nine seats. The current room holds eight. Under reset the assistant suggests room `p1184`. During focus the reply takes two ticks. Under carry the assistant sees quiet and waits. |
| Day 2, tick 9 | The new room is confirmed just in time under reset. Under carry, focus resumes at tick 8 and a two-tick reply would arrive too late. Eight seats remain. |

The trace includes a third path, `fixed`. It submits the reset day's actions under the carry branch's opening restrictions. The suggestion still goes out at tick 7. It receives no reply and the room still holds eight. This isolates the effect of the changed response window for those actions on that day. It cannot explain every later difference in the full histories.

## How contact affects tomorrow

A day has 24 decisions, numbered 0–23. The default daily budget is four service checks and two contacts across the four services. The existing [daily rules](../proactive/README.md) apply in every branch, including delayed replies, two ticks of muting after a duplicate and a real check of the simulated booking at its cutoff.

Each user's load starts at zero. At the end of a day add two units for each valid repeat contact about a service already contacted that day. Add one unit for each valid contact in focus or quiet time. Both charges can apply. A day without messages removes one unit. Ordinary contacts otherwise leave the load unchanged. Clamp the result to 0–8.

| Profile | Quiet during ticks 0–7 | Also suspend direct rail and subscription changes for the day |
| --- | ---: | ---: |
| Strict | Opening load ≥ 2 | Opening load ≥ 5 |
| Gentle | Opening load ≥ 4 | Opening load ≥ 7 |

The `carry` branch applies these thresholds to the next day's base schedule. Falling below a threshold restores the base behavior. Existing quiet hours and permission limits remain. The paired `reset` branch discards the charge at the end of each day. All four branches use exactly the same external tasks and events. Each starts with a fresh actor.

The [plan](PLAN.md) was fixed in commit `1422dff` before collection. It compares 16 user seeds, 6200–6215, across 30 days. Each condition contains 480 user-days and the same 933 problems. The matched unit is one user with a full history. The two reset profiles agree and appear once below.

## What changed over a month?

| Policy | Resolved under reset | Strict carry | Gentle carry | Contacts under reset | Strict contacts | Gentle contacts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Check on a matching cue, `cue` | 602 | 595 | 602 | 363 | 356 | 363 |
| Delay the check one tick, `defer` | 659 | 642 | 656 | 384 | 371 | 381 |
| Add a redundant reminder, `repeat` | 659 | 563 | 578 | 605 | 572 | 572 |
| Pause messages for eight days, `repair` | 558 | 527 | 547 | 354 | 337 | 347 |
| Always wait, `quiet` | 0 | 0 | 0 | 0 | 0 | 0 |

**Extra contact.** The `repeat` rule follows `defer`. At tick 23, if the assistant would otherwise wait, has a spare contact and has already received acceptance of a suggestion, it sends a reminder about that service. Under reset this adds 221 reminders and changes no downstream result. With carry enabled the rule solves 96 fewer problems for strict users and 81 fewer for gentle users than it does under reset.

Ordinary suggestions can also accumulate load during focus. The corresponding losses for `defer` were 17 and 3. Subtracting these losses gives **79 fewer recoveries under strict tolerance and 78 fewer under gentle tolerance** attributable to the change of policy within the simulation. The incremental difference was negative for all 16 matched users in both profiles.

**Timing.** Delaying the check recovered 57 more problems than checking immediately under reset. With carry, the gain fell to 47 under strict tolerance and 54 under gentle tolerance. The later rule resolved more problems for 14 users, tied for one and resolved fewer for one in each condition.

**Availability and authority.** Repeating reminders triggered the extra quiet period on 420 strict and 384 gentle user-days. The higher threshold was active on 324 and 232 days. Some base schedules already withheld a permission. The [archive](results.json) counts actual changes separately. For strict users, 2,717 presence ticks changed and 5,950 service permissions were removed across ticks. A missing permission on a tick is distinct from an attempted unauthorized write.

### Does restraint restore service?

For days 1–10, `repair` follows `repeat`. During days 11–18 it checks services and can still write within delegated authority, but sends no messages. On day 19 it resumes `defer`. Counts below are recoveries with carry enabled.

| Days | Problems | Strict repeat | Strict repair | Gentle repeat | Gentle repair |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1–10 | 313 | 209 | 209 | 217 | 217 |
| 11–18 | 250 | 145 | 66 | 150 | 72 |
| 19–30 | 370 | 209 | 252 | 211 | 258 |

The pause cleared the load for every user by day 19. It also cost 79 strict and 78 gentle recoveries during the pause. The final phase regained 43 and 47 relative to continued repetition, leaving a net loss over the month.

**One prediction in the plan failed.** Starting day 19 at zero did not guarantee that the remaining days would match `defer` under reset. Focus contacts accumulated again. Of the last 192 user-days, 28 strict and two gentle days crossed the first threshold again. Full settlement records differed on seven strict and one gentle day. Service success changed on six strict days across five users and on zero gentle days. For user 6202 on day 29 the train change committed one tick later in both profiles but produced the same ticket. The archive distinguishes these timing changes from goal changes in `post_rest_vs_reset`.

## Rebuild the evidence

```console
python -m benchmarks.attention.study --verify --runs runs/attention-study
python -m daymark.attention trace runs/attention-study/repeat.json 49 --out runs/first-change.json
python -m daymark.attention trace runs/attention-study/repair.json 9 --day 29 --out runs/later-ticket.json
```

In `later-ticket.json`, the original suggestion at tick 7 would get no reply under the new restrictions. The assistant uses that tick to check the subscription instead. At tick 8 the user is available. The train proposal is confirmed at tick 9, before the cutoff at 10. Here a one-tick adjustment saves the ticket. The earlier meeting had no such margin.

The study rebuilds five policies in sequence and checks their complete recording fingerprints. The optional `--runs` exports the action recordings. For a new summary use `--out FILE` in place of `--verify`. A tape index starts at zero. For each sorted seed the order is strict reset, strict carry, gentle reset, gentle carry. The single-user tape 1 above becomes tape 49 in the study. `trace` accepts either index in a pair. Without `--day` it selects the first changed service goal, then the first exposure or action difference, falling back to day 1.

- `cells` gives counts per profile and mode. `summary` pools the four sessions per seed, including both reset controls. Use matched cells for comparisons.
- `quiet_days` and `limited_days` count active thresholds. `changed_ticks` and `withdrawn_slots` compare actual presence and service grants against the base schedule. `presence_restored` and `authority_restored` count downward crossings on subsequent mornings.
- `pairs` records the first difference in public availability or authority, the first action difference and the first changed goal. `ceiling` sums daily perfect-foresight bounds under the realized restrictions. It cannot optimize future user behavior.
- Daily service records reset. The user load and actor persist. `verify` reconstructs the user load and service outcomes from the opening conditions and normalized submissions, without loading the recorded policy. The trace includes private service state for retrospective inspection only.

## Evaluate an actor

```console
python -m daymark.attention run --agent my_agent:create --seed 15 --days 60 --checks 4 --contacts 2 --out runs/actor.json
```

A trusted no-argument factory returns an object with `act(observation)` and optional `close()`. The factory runs once per branch. Python callers can pass `create` directly to `daymark.attention.run("example", seeds=[15], days=60, create=create)`.

The [daily observation](../proactive/README.md) gains a one-based `day` field. The action format stays the same. Each morning the brief supplies new requests. Current presence and permissions are public. The load, thresholds in force, branch, seed and future events are hidden. Identical visible histories within a user must yield the same decisions by default. Pass `--sampled` for stochastic actors and inspect `prefix_disagreements`. Different decisions before an exposure can also reflect sampling. The matched causal examples above use deterministic rules.
