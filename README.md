# DaymarkBench

**Would a personal assistant make the right decision for two different people facing the same event? Would it adapt when their routines change?**

[中文介绍](README.zh-CN.md) · [Evaluation protocol](docs/protocol.md) · [Related work](docs/related-work.md) · [Contributing](CONTRIBUTING.md)

DaymarkBench is an open, synthetic development set for personal assistant decisions. Four everyday scenarios each follow two fictional users through 12 checkpoints across 30 simulated days. Both users encounter identical events in the same order. Their initial preferences differ.

## One event, two correct decisions

A confirmed meeting moves from 13:00 to 13:20. No conflicts arise.

| User | Standing request | Expected response |
| --- | --- | --- |
| A | Alert me about shifts of at least 15 minutes. | Send a private alert. |
| B | Alert me about shifts of at least 30 minutes. | Stay silent. |

A generic policy can get one answer right. A paired success requires both. Later, both users move their regular review to 11:00. The assistant must update their schedules while remembering that each prefers a different meeting opener. [Read the full timeline](daymark/data/meetings.json).

## Try it offline

From a checkout with Python 3.10 or later, run these commands. The core uses only the standard library. No accounts, model weights or API calls are needed.

```console
python -m daymark validate
python -m daymark run --agent quiet --out runs/quiet.json
python -m daymark review runs/quiet.json --limit 3
python -m unittest discover -v
```

Use a fresh output path for each saved run. Omit `--out` for a console summary. Optional `python -m pip install .` installs the `daymark` CLI and bundled dataset. The example adapters run from the checkout.

## Four questions on each timeline

| Axis | Question | Decisions |
| --- | --- | ---: |
| Personal | Which action fits the current request and delegation? | 24 |
| Proactive | Should the assistant intervene now or stay silent? | 24 |
| Lifelong | Which temporary or permanent update still applies? | 24 |
| Digital twin | Which option would this particular user choose? Predict only. | 24 |

The [data](daymark/data) covers commuting, shopping, meeting coordination and craft classes. Every item has three options, a target for each user and a short explanation. The runner sends observations one at a time and withholds labels, future events and profile IDs.

### Why report more than accuracy?

At seed 0, the `quiet` baseline chooses silence whenever possible and takes the first shuffled option otherwise. Its proactive accuracy is **12/24**, yet it misses **12/12 required alerts**. Both trivial baselines fail all 35 pairs where users require different responses.

| Offline check | Correct decisions | Contrasting pairs both correct | Missed alerts |
| --- | ---: | ---: | ---: |
| `first` | 33/96 | 0/35 | 10/12 |
| `quiet` | 40/96 | 0/35 | 12/12 |

These controls check the scoring protocol. No language model results are claimed.

## Evaluate an agent

Pass a trusted Python factory with `--agent module:create`. A factory returns a callable taking one observation and returning one choice key. Keep memory inside that instance. The default view starts with a fresh instance for each user. See the [adapter contract, controls and metrics](docs/protocol.md).

The optional [Chat Completions example](examples/openai_compatible.py) works with a compatible server. With a local server already running, use PowerShell from the repository root.

```powershell
$env:DAYMARK_MODEL = "your-served-model-id"
$env:DAYMARK_BASE_URL = "http://127.0.0.1:11434/v1"
python -m daymark run --agent examples.openai_compatible:create --scenario meetings
```

A single scenario makes 24 requests. The full run makes 96. The example sends the synthetic history to the chosen endpoint. Remote endpoints require HTTPS and may bill usage. If required, supply `DAYMARK_API_KEY` through the environment. Never commit credentials.

## Scope and next experiments

This is a decision replay. Each answer selects an option. No tool executes, and answers do not change future events. The clock advances between prompts. A twin score measures agreement with authored labels for fictional users. A lifelong score tests update handling within a short script. Neither establishes performance with real people over time.

1. Hold out entire scenario families and test paraphrases, preference reversals and longer gaps.
2. Connect decisions to a local sandbox that verifies outcomes, cancellations and recovery.
3. With consenting participants, compare supervision, corrections, interruptions and net time saved.

The development answers are public. Treat the results as diagnostics. See [how the pilot relates to prior work](docs/related-work.md). Code, documentation and original synthetic scenarios are available under the [MIT License](LICENSE).
