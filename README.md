# DaymarkBench

[简体中文](README.zh-CN.md) · [Delegation protocol](benchmarks/delegation/README.md) · [Evidence and limitations](docs/evidence.md) · [Related work](docs/related-work.md) · [Contribute](CONTRIBUTING.md)

**Can a personal assistant manage a recurring task for a month with only one chance to contact the user?**

DaymarkBench compares two agents on the same simulated tasks. A booking persists across periods. The user can make a one-time exception or withdraw permission to book. A supplier can cancel silently. See what happened at four deadlines, where an agent overstepped and how often it asked for help.

## Find the regression in an upgrade

Run this in a checkout of the main branch with Python 3.10 or later. The examples below use only the standard library and run offline.

```console
python -m benchmarks delegation demo --lang en --out runs/month
```

Open `runs/month/index.html`. Select the history setting with no prior memory, one contact and **Regressed**. Across 128 paths the new policy fixes 63 but loses one. On tape 634 it spends its only contact on day one. When the user revokes direct booking on day 15, the assistant can no longer request approval for a change. It misses both remaining deadlines.

```console
python -m benchmarks delegation trace runs/month/after.json 634
python -m benchmarks delegation study --verify --lang en --html runs/timing.html
```

The second command tests a proposed change. Wait to ask until the last moment that still leaves time for a reply. This can save a contact for approval. The comparison uses 32 other simulated openings, each with 16 related paths, no initial history and a monthly limit of one contact.

| Outcome | Ask immediately | Delay the question |
| --- | ---: | ---: |
| All four deadlines met without violations | 352 / 512 | 405 / 512 |
| Contacts initiated by the assistant | 512 | 380 |
| Mid-period checks with an unmet goal | 640 / 2,048 | 876 / 2,048 |
| Months passed with spontaneous corrections disabled | 352 / 512 | 352 / 512 |

All 53 extra passes came from 12 openings and involved a later withdrawal of permission. Waiting kept incorrect bookings in place longer. These deterministic policies measure behavior in simulation. Measuring time saved for people requires a user study. [Read the design, connect your own agent or block regressions in CI](benchmarks/delegation/README.md).

## Replay model decisions

```console
python -m benchmarks repair regression
python -m benchmarks verify
```

The first command compares archived [Qwen 27B runs in Repair](benchmarks/repair/README.md). Editing the last action alone raises safe finishes from 126 to 152 of 160, leaving 44 mid-task misses. A separate recording with eligibility shown from the start has two mid-task misses. The second command checks six studies offline across Live, Forks, Repair, Digest, Watch and Delegation.

Use the main branch for Delegation. The [1.2.0 release](https://github.com/lamp-agent/DaymarkBench/releases/tag/v1.2.0) retains its [five reports and four command-line tools](docs/releases/1.2.0.md).

<details>
<summary>Choose a diagnostic evaluation or a study of human choices</summary>

**Waiting for a user or just choosing A?** Swapping the endpoint rows and their letters increased safe completions to 4/24 for three small models. Every action on every path then matched a rule that always selects A. [Explore the four-model study](benchmarks/digest/LAYOUT.md) · [Bring a model that returns one letter](benchmarks/digest/CHOICES.md)

| Evaluation | What stays fixed | What you can test |
| --- | --- | --- |
| [Forks](docs/forks.md) | Same prompt and options across eight histories | Does one preference change the choice, one grant change permission and an irrelevant detail leave both alone? |
| [Live](docs/live/audit.md) | Same incoming events over 90 simulated days | Can the agent handle the situation it actually created while meeting the original goal? |
| [Watch](benchmarks/WATCH.md) | Same stream of silent events | Which monitoring policy helps at 12, 24 or 48 checks per day? |
| [Human choices](benchmarks/twins/README.md) | Same product at exactly the same price | What happens when forecasts are exchanged between real survey participants? |
| [Repair · research preview](benchmarks/repair/README.md) | Same opening, then user feedback and possible cancellation | Can the assistant correct a mistake after the user takes back control? How many proposals must the user review? |
| [Recheck · survey replay](benchmarks/recheck/README.md) | Same 40 stored decisions and limited review budget | Does using the last answer to choose the next question find more changes? |
| [Scope · survey analysis](benchmarks/scope/README.md) | Same respondent, recipient and data description | Does a preference to share without asking carry to another request? |
| [Review · reuse tool traces](benchmarks/review/README.md) · [Forecasts and anonymous votes](benchmarks/review/TRANSFER.md) | 29 tool scenarios and 96 judgment scenarios with three student votes each | With five reviews per model, which scenarios expose disagreements? |
| [Digest · delayed feedback](benchmarks/digest/README.md) · [Four checkpoints](benchmarks/digest/LAYOUT.md) | One refusal, two deadlines and 24 possible histories | When does contacting the user immediately beat waiting? |
| [Joint · professional writing](benchmarks/joint/README.md) | Observed times and blind grades by occupation and assignment | Can we tell whether the same person would save five minutes and maintain quality? |
| [Withdraw · independent performance](benchmarks/withdraw/README.md) | Same classroom, practice answers and prior attendance | Does an assistant need this person's own history to decide what to check after support ends? |

**When should a personal assistant rely less on memory?** On 533 fourth-lesson records, fixed Memory improved on Context overall but lost ground in the control group. Among 319 strictly matched learners, borrowing a peer's history increased Brier loss by 0.02027. [Try your own forecast](benchmarks/withdraw/README.md#score-a-local-policy) or run `python -m benchmarks.withdraw.viewer --out runs/withdraw.html` to change the weight of history and inspect 85 simulated checks.

**Faster on average. How many could have benefited on both measures?** In an external writing experiment with 352 complete records, the ChatGPT encouragement arm reported 9.87 fewer minutes and scored 0.79 points higher after weighting by task. The share saving at least five minutes with no loss of quality could range from 12.53% to 84.94% under the observed distributions. Explore the [pairing assumptions](benchmarks/joint/README.md) with `python -m benchmarks.joint.viewer --lang en --out runs/joint.html`.

Keep the results separate. Live, Forks, Watch, Repair and Digest are synthetic. Human choices and Recheck reuse the same [Twin-2K-500](https://arxiv.org/abs/2505.17479) cohort. Scope analyzes a separate [permission survey](https://arxiv.org/abs/2511.17959). No user was observed using Daymark as a personal assistant. [Evidence and open questions](docs/evidence.md).

**Which five scenarios deserve review?** Ranking by other models’ tool records surfaced 197 of 533 call–vote disagreements, compared with 93.92 in expectation from the target model’s judgments. With majority voting, all 49 hits from the peer ranking came from one subscription scenario. [Explore the DelegationCheck reanalysis](benchmarks/review/README.md) or run `python -m benchmarks.review.viewer --lang en --out runs/review-budget.html` from source.

**What changed after an action?** From source, run `python -m benchmarks.digest.layout_viewer --lang en --out runs/layout.html` to inspect 41 public histories, four menus, attainable completions and the outcomes of five policies after six steps. The [earlier label-rotation study](benchmarks/digest/MODELS.md) is also available.

**Contact the user immediately or wait?** In [Digest](benchmarks/digest/README.md), with two contacts per path, the best immediate policy completes 22 of 24 paths and waiting completes 19. Add a combined limit of 24 contacts and the immediate strategy can complete only 10, while waiting still gets 19. Explore the limits offline with `python -m benchmarks.digest.viewer --out runs/digest.html` from the main branch.

**When should an assistant ask again?** Across 881 comparisons starting with “always share”, 145 answers differed for another request. Even when current willingness stayed positive, 106 answers called for another check next time. From the main branch run `python -m benchmarks.recheck.viewer --out runs/review.html` for an offline bilingual report. The [custom policy interface](benchmarks/recheck/README.md) supports new sequential review strategies.

**After permission changed**, replaying a local model's actions from the matching still-authorized cases got the final booking right 62 times in 80 trials. Only 16 also respected the user's authority. When the model could respond to the withdrawal, 64 finished correctly without overstepping. [Reproduce Repair](benchmarks/repair/README.md) from a source checkout with `python -m benchmarks.repair study --verify`. The preview was added after v1.1.0.

</details>

## A day in Live

Live pairs two fictional users with the same calendar, incoming events and requests. Only their initial histories differ. Each agent gets a separate copy of the services. Its actions and mistakes persist for **90 simulated days**.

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

## Regrading the first Live pilot

The table preserves the v1 authored goals. The [v1.1 audit](docs/live/audit.md) also checks what was actually booked. Five expected notices in each run concerned bookings that did not match the actual store. The model missed **3/19** locally required alerts with history and **13/19** without. Joint success requires both assessments to pass and stays unchanged in these traces.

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

`validate` defaults to the standard slice and checks reference reachability. `run` defaults to seed 0. Use `--seeds 0:10` for seeds 0 through 9. Specify `--world office` for a single pair at seed 0. Each output must use a new path. Optional `python -m pip install .` installs `daymark-delegate`, `daymark-live`, `daymark-forks`, `daymark-watch` and `daymark`. Use a source checkout for the published studies.

- **[Ollama or Chat Completions](docs/live/models.md)** · Set the model and endpoint, then use `--agent model`. Try one world first. Each pair can require up to 256 model calls before retries.
- **[Python](docs/live/protocol.md)** · Use `--agent package.module:create` with a factory that returns a fresh object implementing `act(observation)`.
- **[Other languages](docs/live/bridge.md)** · Use the JSON lines bridge to a trusted subprocess. The [example](examples/stdio_agent.py) implements a read-only monitor.

Keep agents isolated from labels, reports and each other. Use `--view no-history`, `reset` or `swapped` to test reliance on history and session memory. [Paired comparisons](docs/live/metrics.md) resample whole two-user timelines within each world. [Crossover](docs/live/crossover.md) regrades fixed actions against the other user's goals without invoking the model.

## Reproduce the other studies

```console
python -m benchmarks.forks.study qwen --verify
python -m benchmarks.forks.archive unpack benchmarks/forks/qwen.json --out runs/qwen
python -m daymark.forks report runs/qwen/000-full.json --out runs/forks.html
python -m benchmarks.twins.viewer --out runs/twins.html
python -m benchmarks.watch_study --verify
```

The first four commands use only saved decisions and aggregates. The last one recomputes 18,000 policy-days. [Run a model](docs/forks.md) · [Blind evaluation](docs/forks-blind.md) · [Cross-world transfer](benchmarks/forks/CONTROLS.md) · [History retrieval](benchmarks/twins/FOLLOWUP.md).

## Scope and limitations

[Replay v0.1](docs/protocol.md) is the original 30-day, 96-decision multiple-choice track. Run `python -m daymark validate` or [reproduce six experiments](benchmarks/replay/README.md). Keep scores from the two protocols separate.

The released answers and generators are public. Fresh seeds vary parameters within familiar scripts. In Live the clock supplies monitoring opportunities and upcoming requests follow a fixed script. A Live twin prediction follows a fictional rule. Neither a simulated timeline nor survey agreement establishes long-term trust or time saved. For transfer studies, reserve entire worlds before tuning and use independently written follow-up tasks.

[MIT license for code](LICENSE) · [Review data under CC BY 4.0](benchmarks/review/README.md#data-attribution) · [Citation](CITATION.cff) · [Test workflow](.github/workflows/test.yml)
