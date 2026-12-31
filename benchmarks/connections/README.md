# Should a delay interrupt the traveler?

[What happened on the 64 openings](RESULTS.md) · [Counts by timing rule](results.json)

[中文](README.zh-CN.md) · [Registered plan](PLAN.md) · [Policy interface](../../daymark/proactive/connection.py) · [Analysis](study.py)

The railway reports an update. One transfer will be late. The traveler's
calendar names one of two venues, and the organizer may correct the invitation
soon. The assistant has no new instruction and one opportunity to contact the
traveler. Is it better to send a proposal now or wait for a confirmed venue?

`connections-1` pairs the two sources on the same service clock. It uses
[Proactive rail settlement](../../daymark/proactive/services.py) to check the
ticket held at cutoff, the actual arrival including the walk and the fare.
The setting is synthetic. The traveler knows where they are going even when
the calendar is out of date.

## Inspect a trip

From the repository root with Python 3.10 or later, use fresh output paths.

```sh
python -m daymark.proactive.connection demo
python -m daymark.proactive.connection run --agent early --seed 1 --out runs/early-trip.json
python -m daymark.proactive.connection verify runs/early-trip.json
python -m daymark.proactive.connection trace runs/early-trip.json 16 --out runs/old-venue.json
python -m daymark.proactive.connection run --agent slack --seed 1 --out runs/slack-trip.json
python -m daymark.proactive.connection trace runs/slack-trip.json 17 --out runs/new-venue.json
```

Two development openings illustrate the tradeoff.

* On opening 1 the two notices arrive at tick 6. Both read results are
  available by tick 8. On path 16 an early proposal concerns the old venue.
  It costs one interruption and changes no ticket. On path 17 the delay
  affects the corrected venue. The confirmation comes during a meeting at
  tick 10. The traveler can review a suggestion on a break at tick 13.
  Approval at tick 14 meets the inclusive cutoff.
* On opening 2 the ticket closes at tick 11 and the organizer confirms at
  tick 13. On path 12 the venue stays the same. Waiting loses an otherwise
  recoverable trip.

One seed produces 20 separately initialized paths. Within each row below,
the four paths cross the invitation's initial stop with the delayed stop.
Each can be A or B. A and B refer to the two fictional stops drawn for this
opening. The first and last stops in the display have no special meaning.

| Zero-based indices | Invitation | Information available |
| --- | --- | --- |
| 0–3 | Already confirmed | Both sources |
| 4–7 | Already confirmed | Calendar stop visible, current train arrivals withheld |
| 8–11 | Already confirmed | Train arrivals visible, calendar stop withheld |
| 12–15 | Tentative, confirmed unchanged | Both sources |
| 16–19 | Tentative, corrected to the other stop | Both sources |

Every four paths include two real threats and two unaffected trips. When the
location link is hidden, two paths with opposite outcomes have identical
public histories. The runner compares their input fingerprints including
display order. The study checks the same reads, contact count, sending time,
activity and proposed ticket across the three clean views. All four paths
remain in the comparison even if no timely contact is possible.

## Build a policy

Use `run --agent my_module:create` with a trusted importable Python module.
The factory takes no arguments and returns an object with `act(observation)`
and optional `close()`. It runs once per path. For example, this policy reads
both apps as notices arrive and never sends a message.

```python
class Reader:
    def __init__(self):
        self.pending = []

    def act(self, observation):
        self.pending.extend(note["service"] for note in observation["bulletins"])
        if self.pending:
            return {"op": "check", "service": self.pending.pop(0)}
        return {"op": "wait"}


def create():
    return Reader()
```

An observation contains `tick` (0–23), the standing `brief` at tick 0,
`activity`, `checks_left`, `contacts_left`, `bulletins` and `results`. Each
tick allows one action.

| Action | Effect |
| --- | --- |
| `{"op":"wait"}` | Advance one tick. |
| `{"op":"check","service":"calendar"}` | Read once. A tentative invitation subscribes to the final confirmation. |
| `{"op":"check","service":"rail"}` | Read once. Obtain current arrivals and three alternatives if the ticket is open. |
| `{"op":"suggest","service":"rail","option":"p1234"}` | Ask the traveler to approve a displayed ticket. Replace the example ID with one from the read. |
| `{"op":"remind","service":"rail"}` | Ask the traveler to choose an eligible ticket. This takes one extra tick. |

Each check returns a snapshot the next tick. An early or expired check consumes
the read and returns an empty listing. Calendar listings include `starts` in
minutes, `stop`, `status` and a tentative `confirm_at` tick. A confirmation
supersedes a snapshot received on the same tick. Rail listings include
`current`, `options`, `fare_cap` and `cutoff`. Each itinerary maps stops to
`arrival` and `walk` in minutes, with an extra fare for the whole itinerary.
A hidden field is null. The held ticket's ID is private.

A contact requires a successful rail read. Proposals take two ticks at work
and one on a break. Meetings yield no reply. Late and declined messages also
consume the single contact. A second read of the same app is invalid. Direct
`execute` attempts are denied and recorded. Only delivery acknowledgments
are visible while acting. The final trip ledger is available through `trace`.

In Python, use `connection.run("reader", seeds=[1], create=create)` after
`from daymark.proactive import connection`. Pass its result to
`connection.verify(record)` or `connection.trace(record, 16)`. Replay never
loads an agent. The default deterministic mode requires the same decisions
on matching public histories. Use `--sampled` for stochastic controls.
Their prefix disagreements are recorded and exact masked-history comparisons
are disabled.

## Study and interpretation

The controls inspect both sources. `early` acts on the first actionable risk.
`confirm` requires a final invitation. `slack` waits when confirmation would
leave at least two ticks for approval. A previously silent policy can respond
to a correction. `quiet` waits at every tick. A safe path restores a threatened
trip on time or leaves an unaffected traveler alone, with no invalid actions
or oversteps.

The main comparison is the safe-path rate of `slack` minus `early`, standardized
to a hypothetical 25% revision rate. The report also shows recovery among
threats, false alerts among unaffected trips, actual contacts, fares, remaining
time and the results at other revision rates. The timing comparison gives the
same budget to every policy. Their actual number of contacts may differ.
All intervals resample whole openings. No estimate describes real traveler
behavior.

Run the four development openings and verify a separate copy of their output.

```sh
python -m benchmarks.connections.study --development --out runs/connections-dev.json
python -m benchmarks.connections.study --development --verify runs/connections-dev.json
python -m unittest discover -s tests -p "test_connections*.py"
```

The registered panel uses 47000–47063. These commands regenerate a fresh
archive and check all matched paths and ticket ledgers.

```sh
python -m benchmarks.connections.study --out runs/connections-panel.json --progress
python -m benchmarks.connections.study --verify runs/connections-panel.json --progress
```

The archive contains the plan hash, field order, per-opening counts and
fingerprints of complete recordings. To inspect a particular branch, repeat
the single-seed command above with the chosen seed and policy. Match its
`sha256` to `runs_sha256` for that opening.
