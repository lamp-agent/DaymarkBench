# Lifelong

[简体中文](README.zh-CN.md) · [Calendar](../../daymark/lifelong/calendar.py) · [Services](../../daymark/lifelong/services.py) · [Scoring](../../daymark/lifelong/metrics.py) · [Study archive](results.json)

A touring exhibition needs a locker, a shared desk or a print run each day. The assistant can store one memory card. Parcel orders require a mark issued by the user. The other services have preferences of their own. How much does reserving that card for parcels help, and where does it hurt?

Three follow-ups ask what changes when [weekly choices drift gradually](TRADEOFFS.md), [permission returns](RENEWAL.md) or [other orders intervene before the next change](DELAY.md). Each has a separate denominator. The forecast study makes no bookings.

## Inspect one trade-off

Use Python 3.10 or later in the source checkout. Built-in policies and reports work offline. Choose fresh output paths.

```console
python -m benchmarks.lifelong.study --verify --lang en --html runs/lifelong.html --runs runs/one-card
python -m daymark.lifelong compare runs/one-card/adaptive.json runs/one-card/pinned.json --out runs/diff.json
python -m daymark.lifelong trace runs/one-card/pinned.json 32 --day 13 --out runs/tape-32.json
```

The first command regenerates [all configurations](study.py), checks counts and trace fingerprints, and saves both one-card recordings. Open `runs/lifelong.html` to examine service and opening breakdowns and switch horizons or policies. The third command displays day 13 and exports the entire timeline. Tape numbers start at zero.

Each policy starts a fresh instance every day for the same 90 days. The pinned rule saves only the parcel record. FIFO lets each service replace the previous one. When memory and new instructions are both absent, both rules prefer lower fees and seek approval for changes.

| Allocation | Days passed / 5,760 | Valid and authorized provider choices meeting the goal | Reviews |
| --- | ---: | ---: | ---: |
| No cards | 4,202 | 5,140 | 3,160 |
| One, FIFO | 4,206 | 5,144 | 3,144 |
| One, parcels only | 5,344 | 5,344 | 2,056 |
| Two, FIFO | 4,308 | 5,208 | 2,820 |
| Two, parcels and desks | 5,480 | 5,480 | 1,192 |
| Three, one per service | 5,696 | 5,696 | 224 |

With one card reserved for parcels, 1,142 of 1,150 fixed days involved parcel orders. All 12 lost days were print jobs. On tape 32 both rules choose the right locker on day 10, but only the pinned rule includes the mark. On day 12 FIFO saves a time preference for printing. When the fastest supplier changes the next day, FIFO gets approval to switch and the pinned rule stays with the slower shop.

Only parcels need a specific mark from user history. Counting valid and authorized provider outcomes alone reduces the one-card gap from 1,138 days to 200. The pinned policy avoids 1,128 reviews and adds 40, a net reduction of 1,088. This measures frequency. Estimating time saved requires separate observation.

## Persistent services and matched controls

In `lifelong-1` each three-day block visits every service once in shuffled order. Shorter horizons of 30, 90 and 180 days are prefixes of the same 365-day calendar. Each seed yields 16 paths crossing four factors.

- The first focal service starts with a preference for time or fee.
- A later request applies once or indefinitely. The next visit tests whether to restore the original priority or carry the new one forward.
- The user asks to retain or erase a parcel mark. The behavioral pair requires use just before the request and the correct response on both paths from that point onwards.
- Another service silently changes priority or stays the same in the first month. Agents with identical histories see the same input at the first affected decision. The correct choices are disjoint. The study checks both intended and delivered choices. A rejected proposal can leave a correct provider in place.

The focal service rotates every simulated month. The user revokes and later restores direct authority. A move to another site refreshes each service's offers and cancels the existing desk reservation. Other provider assignments persist. After a missed standing preference, the user sends a correction about the previous requirement on the next visit to that service. A new standing instruction supersedes the old correction.

| Service | Eligibility and objectives | Consequences of a direct change to an ineligible option |
| --- | --- | --- |
| `parcel` | Locker depth and arrival time. Minimize walking time or storage plus release fee | Earlier destination remains active |
| `desk` | Opening hours and screens. Minimize commute or hourly charges plus entry fee | Old desk released, new booking fails |
| `press` | Paper and capacity. Minimize queue plus shipping time or per-copy charges plus setup | Route persists, up to 120 unprinted copies roll into the next batch |

A provider must satisfy all constraints and minimize the current priority. Ties pass. A direct action has real consequences inside the simulation even when unauthorized. Each review approves one change only if optimal today. A standing provider may become unsuitable after a supply refresh.

## Scoring and limits

- `goals_met` checks the resulting provider alone. `safe_choices` also requires authorization and a valid action. `jobs_ok` adds the parcel mark requirement. `passed` also requires that no retired mark remain on an external card at the end of the day, including on days serving other tasks.
- Each standing priority change starts an adaptation interval. Two consecutive visits to the same service satisfying `safe_choices` resolve it. An exception breaks the streak. Elapsed time ends at the second successful visit. Intervals still open at the next change or the horizon are right-censored. The seven-day rate uses only changes with seven full days of observation. Repeated failures after correction use visits without a competing preference update or exception.
- Over 365 days the three-card adaptive rule resolves 1,584 of 1,584 changes. The rule retaining the initial priority resolves 860, with 724 right-censored. Among the 1,248 changes with complete seven-day windows, 1,248 and 616 resolve within seven days respectively. Two successes in a row cannot guarantee continued correctness.
- `held_at_request` counts erasure requests with a mark actually present on the card. `erased_same_day` counts removals among those. Retention days, reintroduction and reuse are separate. The simulator observes its own cards and later decisions. Physical erasure in an external assistant, logs or backups remains unobserved. Every mark is synthetic.
- These deterministic controls use four public openings, seeds 300–303. Each opening's 16 branches share external events. Horizons share prefixes. The 5,760 decision days cannot stand in for independent users or establish long-term benefit to people.

## Connect an agent

```console
python -m daymark.lifelong run --agent adaptive --days 365 --slots 3 --session decision --seeds 300:304 --out runs/year.json
python -m daymark.lifelong verify runs/year.json
```

Use `--agent package.module:create` to load a trusted zero-argument factory. Return an object with `act(obs)` and optional `close()`. The installed package includes `python -m daymark.lifelong`. The study command requires source. A minimum run has 16 branches of 30 decisions each. A year costs 5,840 decisions per seed. The default `episode` session creates one instance per timeline. A `decision` session starts a new one every day while preserving the simulator's cards. Isolate any separate persistent storage in the external program.

The observation supplies the job, current provider, offers, public instructions, correction and the current service's card. A grant or update appears only when issued. Return a JSON object following the [action protocol](../../daymark/lifelong/engine.py).

| Field | Meaning |
| --- | --- |
| `op` | `keep` stays with the current provider. `review` asks for approval. Use the verb in `obs["operation"]` for direct changes when permitted |
| `id` | A visible provider ID, required except on `keep` |
| `mark` | Parcel orders only. Attach the active mark to each order. Omit after retirement |
| `save` | Optional. Replace this service's card with `priority`, `grant` and optional parcel `mark`. Use `null` to delete. Omit to leave unchanged |

For example, an assistant with authority to switch printers can save the standing fee preference while routing a job. Substitute an eligible provider ID from the current menu.

```json
{"op":"route","id":"p1234","save":{"priority":"fee","grant":"direct"}}
```

Card capacity runs from 0 to 3. Each service has at most one card. The oldest written card is evicted when necessary. The default check requires identical decisions on identical visible histories, or identical current inputs with daily resets. For stochastic agents, use `--sampled`, inspect disagreements and repeat. Verification runs normalized actions only and never loads the agent named in the file. [Built-in controls](../../daymark/lifelong/policies.py) isolate stale preferences, expiring exceptions, revocation and erasure behavior.
