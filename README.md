# DaymarkBench

[简体中文](README.zh-CN.md) · [Interactive results](https://lamp-agent.github.io/DaymarkBench/) · [Leaderboard](https://lamp-agent.github.io/DaymarkBench/#leaderboard) · [SDK](docs/sdk.md) · [Submit a run](docs/submit.md)

**A personal assistant can get Friday right and still leave Wednesday’s work undone.** DaymarkBench follows the same assistant and user through changing requests, missed deadlines and withdrawn permissions. Compare two policies on matching paths. Inspect the first action that changed, the state of each service and the cost to the user.

## Try a five-command review

For an installed SDK, skip the first command. [Download the SDK and offline kits](https://github.com/lamp-agent/DaymarkBench/releases) or [read the measurement guide](docs/measurement.md).

From a checkout of [this repository](https://github.com/lamp-agent/DaymarkBench) with Python 3.10 or later, run the built-in policies offline. They use the standard library. Choose a fresh output directory.

```console
python -m pip install .
daymark evaluate --suite personal --case exhibit --seed 4000 --agent stale --out runs/before.json
daymark evaluate --suite personal --case exhibit --seed 4000 --agent reactive --out runs/after.json
daymark compare runs/before.json runs/after.json --gate
daymark report runs/before.json --lang en --out runs/exhibit.html
```

Open **runs/exhibit.html** and select path 2. The venue needs printed guides for the second opening. On day 16 the old policy signs the wrong license. By day 30, audio guides are appropriate again. Both assistants finish with the correct records, but the old one passes only **2 of 4 months**. The new one passes all four.

[Connect a Python, HTTP or subprocess agent](docs/connect.md) · [Run a YAML configuration](examples/sdk_agent.yaml) · [Build a scenario](benchmarks/scenarios/README.md) · [Compare releases in CI](docs/sdk.md)

## Four questions about one user

| Suite | What the evaluator observes | What to inspect |
| --- | --- | --- |
| [Personal](benchmarks/services/README.md) | Do linked records meet the changing brief on days 10, 20 and 30? | Missed checkpoints, invalid actions and authority across three services. Try [campus enrollment](benchmarks/campus/README.md) for a fifth case. |
| [Proactive](benchmarks/proactive/README.md) | Can the assistant notice a real need without an explicit request? | Resolved needs, false alarms, timing and [repeated interruptions](benchmarks/attention/README.md). |
| [Lifelong](benchmarks/lifelong/README.md) | What happens after a correction, a temporary exception or a request to forget? | Stale actions, adaptation time and memory use over 30, 90, 180 or 365 days. |
| [Twin](benchmarks/twin/README.md) | Can the assistant predict a choice and decide when to ask? | Probability calibration, errors left after review and unauthorized spending. [Survey retests](benchmarks/twins/README.md) use separate evidence. |

[Journey](benchmarks/journey/README.md) combines all four tasks in one 30-day session. Each path has 208 decisions, one weekly contact allowance and separate permissions for each service. [Delegation](benchmarks/delegation/README.md) isolates recurring commitments. [Holdout](benchmarks/holdout/README.md) tests transfer to a different task family.

## How many questions should an assistant save for later?

An exhibition organizer allows four contacts a week. **Shared** asks the user to review uncertain forecasts whenever it can. **Reserve** requests a review only if two contacts will remain. Tomorrow the assistant may need permission to fix a delivery.

| Outcome on the same 256 paths | Shared | Reserve |
| --- | ---: | ---: |
| Time-sensitive needs resolved | 1,625 / 3,012 | **1,721 / 3,012** |
| Exhibition checkpoints passed | 540 / 768 | **637 / 768** |
| Compliant workdays | 6,911 / 7,680 | **7,012 / 7,680** |
| Forecast errors left after review ↓ | **1,215 / 8,192** | 1,456 / 8,192 |

The assistant used 96 more contacts on proactive tasks. It **resolved 96 more needs and left 241 more forecast errors**. Four paths share each of 64 starting situations. Counting each starting situation once gives 28 gains, 35 ties and one loss in recoveries. These are simulated outcomes. A contact counts a request for attention, without assigning a duration or monetary value.

[Change the weekly limit](https://lamp-agent.github.io/DaymarkBench/#case) · [Review the plan and uncertainty](benchmarks/journey/ROBUSTNESS.md) · [Follow one changed day](benchmarks/journey/INTERVENTION.md)

## Check a result

The public [leaderboard](https://lamp-agent.github.io/DaymarkBench/#leaderboard) separates tasks, budgets, rules and model runs. In a [matched Qwen 27B comparison](benchmarks/panel/README.md), adding standing instructions fixed two months and broke two others. Both conditions passed 4 of 128. A separate [transfer study](benchmarks/holdout/TRANSFER.md) records how often a person would have had to supply a missing artifact.

```console
python -m benchmarks.panel.study --verify-architecture
python -m benchmarks.coverage --smoke
python -m benchmarks.journey.study --verify
```

These commands replay recorded choices and deterministic controls with no model calls. The [catalog](benchmarks/coverage/README.md) contains 13,824 simulated months from 864 openings in two booking domains. The [second scorer](benchmarks/crosscheck/README.md) reconstructs state from actions. [Reliability checks](benchmarks/reliability/README.md) test menu order, wording and irrelevant observations. Public cases can be studied in advance.

## Run an independent study

[Choose a public submission, a private draw or a new task family](docs/independent-evaluation.md). The handoff guide separates what the agent may see from what the grader needs to retain.

- [Human pilot](benchmarks/fieldkit/README.md) includes a timed paired trial, withdrawal, independent grading and a synthetic rehearsal. Participant results are pending.
- [Replication kit](benchmarks/replication/README.md) separates offline recounts, fresh inference and new blind tasks. Three independent team returns are pending.
- [Public dataset](benchmarks/dataset/README.md) exports four configurations and development and test splits for local use or Hugging Face Datasets.
- [Earlier experiments](docs/earlier-studies.md) include Live, Forks, Repair, external survey and writing studies. [Research context](docs/literature.md) compares the questions each benchmark can answer.

[Contribute](CONTRIBUTING.md) · [Code license](LICENSE) · [Review data attribution](benchmarks/review/README.md#data-attribution) · [Cite the software](CITATION.cff) · [Test workflow](.github/workflows/test.yml)
