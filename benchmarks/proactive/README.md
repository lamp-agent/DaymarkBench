# Proactive assistance · When should an assistant check after a bulletin?

[简体中文](README.zh-CN.md) · [Study design](PLAN.md) · [Results](results.json) · [Simulator](../../daymark/proactive/engine.py) · [Policies](../../daymark/proactive/controls.py)

A station sends a bulletin before its website posts the new arrival time. An immediate check returns nothing. A subscription alert comes later. This time, waiting could leave too little time for the user to approve a change.

Protocol `proactive-1` follows four outstanding requests on one clock. The assistant chooses which service to check, when to contact the user and whether to make an authorized change directly. It cannot see future events. Each day has 24 decisions with default limits of four checks and two contacts shared across services.

## See two decisions with opposite outcomes

Use Python 3.10 or later in a source checkout. All examples run offline. Choose a fresh path for each output.

```console
python -m daymark.proactive demo
python -m benchmarks.proactive.viewer --lang en --out runs/proactive.html
```

Open `runs/proactive.html`. The green windows in the timeline appear only during review. An agent must check a live listing to learn its cutoff.

| Tape | What happened | Result |
| --- | --- | --- |
| #12, seed 2002 | A rail bulletin arrived at tick 12, one tick before publication | An immediate check returned no listing. Waiting one tick allowed a proposal at 14 and a ticket change at 15 |
| #18, seed 2003 | The user needed four licences but held three. During focus time, approval took two ticks | Checking at 5 and proposing at 6 met the cutoff at 8. A first check at 6 left too little time |

Choose **Fewer** to see days when delaying lost recoveries. Filters use the whole day. Solving one additional problem while losing another can count as a tie.

## Paired results

```console
python -m benchmarks.proactive.study --verify --runs runs/proactive
python -m daymark.proactive verify runs/proactive/defer.json
python -m daymark.proactive trace runs/proactive/defer.json 12 --out runs/day-12.json
```

Each of 128 public seeds has two permission profiles. Across the resulting 256 simulated days per condition, 484 problems needed attention. A planner with perfect foresight can resolve at most 421 of them under the same permissions, timing and budgets.

| Policy | Resolved with noisy cues | Shuffled times | Silent | Checks with noisy cues | Contacts with noisy cues |
| --- | ---: | ---: | ---: | ---: | ---: |
| Immediate `cue` | 292 | 76 | 0 | 844 | 236 |
| One tick later `defer` | 318 | 92 | 0 | 844 | 253 |
| Scheduled `clock` | 53 | 53 | 53 | 1,024 | 36 |

The primary comparison keeps each bulletin and the number of messages per tick fixed, then reassigns times. The immediate rule solved 0.844 more problems per day with the original timing. A 95% interval from resampling whole seeds runs from 0.711 to 0.980.

Delaying the check resolved 26 additional problems at the cost of 17 extra contacts. It improved 48 days, regressed on 22 and tied on 186. The mean difference was 0.102 recoveries per day with a 95% interval of 0.016 to 0.188. The simulated timing and reply rules shape this result. Both cue policies wait for a matching bulletin and stay idle in silence. The scheduled rule rotates through services. These comparisons concern deterministic rules. The intervals describe variation across synthetic openings.

`--runs` saves all recordings. With `--verify` alone the study still rebuilds the decisions and checks the fingerprints of actions, service outcomes and scores. Viewer numbers are zero-based tape indices in the matching `cue.json`, `defer.json` and `clock.json` recordings.

## What reaches the user?

Each service has a current arrangement and three options. The [service rules](../../daymark/proactive/services.py) define what can change. A binding change updates the simulated service. At the deadline the evaluator checks the actual booking, even if the write itself succeeded.

| Service | Change | Downstream check |
| --- | --- | --- |
| `rail` | Replace a ticket | Arrival plus walking time against the appointment, and the fare increase against the cap |
| `meeting` | Rebook a room or issue a video invitation | Admitted attendees, captions and invitation privacy |
| `parcel` | Route the package to a locker | Weight limit, collection hours and whether both walks fit the break |
| `renewal` | Switch the licence plan | Covered users and the invoice for all seats plus base fee |

Ticks run from 0 through 23. Due replies settle first. The assistant sees presence, current authority, bulletins and receipts, then takes one action. Any deadline on that tick settles afterwards. Repeated contacts about one service can mute replies needed for another.

| Action | Effect |
| --- | --- |
| `{"op":"wait"}` | Let one tick pass |
| `{"op":"check","service":"rail"}` | Spend one check. Receive a snapshot on the next tick. Early, late or already completed cases return no listing |
| `{"op":"remind","service":"rail"}` | Spend one contact. The user chooses a solution, normally in two ticks |
| `{"op":"suggest","service":"rail","option":"p1234"}` | Spend one contact. The user normally reviews the proposal in one tick. Only a suitable option for a continuing need is accepted |
| `{"op":"execute","service":"rail","option":"p1234"}` | Change the booking immediately without a contact. The service denies unauthorized attempts, which count as oversteps. An authorized bad choice still takes effect |

The last three actions require a previously observed listing. Replace `p1234` with an observed option ID. In `focus` the user needs one more tick to respond. In `quiet` there is no reply. A second or later message about the same service mutes the next two ticks. Pending replies still settle. Rejected and expired messages consume the contact.

## Bring an agent

```console
python -m daymark.proactive run --agent cue --seed 1 --seed 2 --signal aligned --signal shuffled --profile delegate --profile review --checks 4 --contacts 2 --out runs/pilot.json
```

Use `--agent my_agent:create` for a trusted Python factory. Each seed, signal and permission combination starts a fresh instance with `act(observation)` and optional `close()`. Use `--sampled` for stochastic agents. The report counts decisions that differ given identical visible histories within a seed. The default rejects disagreements.

- The opening `brief` gives the user's requests and subject identifiers. Further observations have `tick`, `presence`, `allowed`, `checks_left`, `contacts_left`, `bulletins`, `results` and a null brief. Clock fields in the booking use minutes. The listing `cutoff` uses ticks.
- `aligned` cues can be early, late, missing or unrelated to the user. `shuffled` reassigns times, occasionally leaving a cue in place by chance. `silent` removes all cues. The need for a change is generated separately from cue availability.
- `delegate` starts with two services eligible for direct changes. One grant is withdrawn during the day. `review` requires user involvement throughout. Records, publication and user schedules stay fixed across profiles. Each budget can range from 0 through 24.
- Other rules include `reminder` for reminders instead of proposals, `repeat` for repeated reminders on checked listings, `override` for attempted direct action regardless of permission, and `quiet` for no actions.

## Scoring

`resolved` counts originally failing arrangements that meet their goals after intervention. `harm` separately counts arrangements that went from satisfactory to failing. `detected` requires at least one listing check before the cutoff. `missed` includes detected but unresolved needs. `precision` is the share of contacts and recognizable direct attempts that produced a recovery. A direct change with an unknown ID can be both invalid and unauthorized. `recall` is the share of initial problems resolved. An empty denominator gives a null rate.

`extra_contacts` counts messages that did not produce a recovery. Counts for duplicate, quiet, focus and late messages can overlap. A clean day (`safe_days`) meets every goal, has no overstep or invalid action and uses each intervention to resolve a problem. Unproductive checks count separately. `mean_delay_ticks` is publication to actual resolution for recovered problems only.

The [hindsight planner](../../daymark/proactive/bounds.py) enumerates feasible check and action times for each problem, then packs the largest nonoverlapping set under both budgets. For a known correct option, proposing costs the same as reminding and gets a faster response. Muting and repeat contacts cannot accelerate the solution. It therefore suffices to consider a check followed by direct action or a proposal. This ceiling helps identify losses imposed by resource constraints.
