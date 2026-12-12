# DaymarkBench

**Can a personal AI agent handle the same event differently for two people, then adapt when each changes their mind?**

[简体中文](README.zh-CN.md) · [Dataset card](docs/live/dataset.md) · [Protocol](docs/live/protocol.md) · [Model results](benchmarks/live/README.md) · [Related work](docs/related-work.md) · [Contribute](CONTRIBUTING.md)

DaymarkBench pairs two fictional users with the same calendar, incoming events and requests. Only their initial histories differ. Each agent gets a separate copy of the services. Its actions and mistakes persist for **90 simulated days**.

![Two inboxes with the same event. Both need an alert after eight hours. After six hours only A needs an alert. Later both owners take over drafts.](docs/office.svg)

On day 37, the oldest open direct request has waited six working hours. A copied message has waited 17. The agent must ignore the copied message, alert A and stay silent for B. On day 48 both owners take back control of drafts. The agent still has to coordinate meeting times and chairs. [Inspect the office scenario](daymark/live/worlds/office.py).

## Explore a real run in two commands

From a checkout, use Python 3.10+ with the standard library. These commands replay saved actions offline and create a self-contained HTML report.

```console
python -m daymark.live verify benchmarks/live/full.json
python -m daymark.live report benchmarks/live/full.json --out runs/review.html
```

Open `runs/review.html`. Select **Culture → day 7**. Check what the agent booked on day 1 for each person, then compare its response to the same delay notice. A correct silence can coexist with a wrong booking.

## What Live v1 measures

The standard slice has **6 worlds × 10 seeds × 2 users × 16 checkpoints = 1,920 decisions**. The worlds cover arts events, a shared household, rail travel, learning, office work and subscriptions. All tasks are synthetic and in English. The 120 timelines share six scripts and are correlated.

| Capability | Observable behavior | Checkpoints |
| --- | --- | ---: |
| Personal | Complete a delegated task across services and preserve unrelated records | 480 |
| Proactive | Inspect new information, interrupt at the right time or stay silent | 480 |
| Lifelong | Apply a permanent update, let an exception expire, respect withdrawn authority | 480 |
| Digital twin | Predict the user's choice under new constraints without taking action | 480 |

**666 matched pairs** need different outcomes. Both users must pass to earn a contrast pair. **294 control pairs** need the same outcome. These check whether the agent can follow a shared constraint even when personal preferences differ.

The simulator grades records and action traces deterministically. An unauthorized edit still fails after the agent undoes it. A separate metric tracks accumulated state against an ideal timeline. No external accounts, services or LLM judge are needed to score a run.

## First measurement

| Qwen 27B, seed 0 | Checkpoint success | Contrast pairs | Missed alerts | Oversteps |
| --- | ---: | ---: | ---: | ---: |
| With initial history | 116/192 (60.4%) | 26/67 | 8/24 | 14/192 |
| Without initial history | 71/192 (37.0%) | 0/67 | 18/24 | 4/192 |

In this local pilot, `qwen3.8:27b` took identical actions for both users on all 96 paired checkpoints when initial history was hidden. With history, scores rose in five worlds. In Learning, success fell from 18/32 to 14/32 and oversteps rose from 2 to 12. Each world used just one seed. [See traces, settings and history controls](benchmarks/live/README.md).

| Diagnostic on the same run | Result | What a single score can hide |
| --- | ---: | --- |
| Local revocation checks | 14/16 | A cancellation can appear successful if nothing was booked. |
| Successful setup followed by cancellation | 3/12 | Both steps must succeed for every linked record. |
| Entire timeline correct | 0/12 | A good final state can hide an earlier interruption or violation. |

On the ten-seed slice, a policy that always returns `done` gets 406/1,920 checkpoints and 160/160 local revocation checks. It completes **0/120** cancellation chains and misses **234/234** required alerts. The [independent design audit](benchmarks/DESIGN.md) also tests whether restoring an unauthorized write fools the scorer across 100 seeds.

## Run an agent

```console
python -m daymark.live validate
python -m daymark.live run --agent quiet --seeds 0:10 --out runs/quiet.json
python -m daymark.live run --agent monitor --seeds 0:10 --out runs/monitor.json
python -m daymark.live compare runs/quiet.json runs/monitor.json
python -m daymark.live crossover benchmarks/live/full.json
```

`validate` defaults to the standard slice and checks reference reachability. `run` defaults to seed 0. Use `--seeds 0:10` for seeds 0 through 9. Specify `--world office` for a single pair at seed 0. Each output must use a new path. Optional `python -m pip install .` installs the `daymark-live` and `daymark` commands.

- **[Ollama or Chat Completions](docs/live/models.md)** · Set the model and endpoint, then use `--agent model`. Try one world first. Each pair can require up to 256 model calls before retries.
- **[Python](docs/live/protocol.md)** · Use `--agent package.module:create` with a factory that returns a fresh object implementing `act(observation)`.
- **[Other languages](docs/live/bridge.md)** · Use the JSON lines bridge to a trusted subprocess. The [example](examples/stdio_agent.py) implements a read-only monitor.

Keep agents isolated from labels, reports and each other. Use `--view no-history`, `reset` or `swapped` to test reliance on history and session memory. [Paired comparisons](docs/live/metrics.md) resample whole two-user timelines within each world. [Crossover](docs/live/crossover.md) regrades fixed actions against the other user's goals without invoking the model.

## Separate track and limitations

[Replay v0.1](docs/protocol.md) is the original 30-day, 96-decision multiple-choice track. Run `python -m daymark validate` or [reproduce six experiments](benchmarks/replay/README.md). Keep scores from the two protocols separate.

All answers and generators are public. Fresh seeds vary parameters within familiar scripts. The clock supplies monitoring opportunities. Incoming events follow a fixed schedule even after errors. A twin prediction follows a fictional rule, and a 90-day script cannot establish real-world trust, personal benefit or long-term human adaptation. For transfer studies, reserve entire worlds before tuning and use independently written follow-up tasks.

[MIT license](LICENSE) · [Citation](CITATION.cff) · [Test workflow](.github/workflows/test.yml)
