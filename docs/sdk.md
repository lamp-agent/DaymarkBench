# Daymark SDK · Run, replay and compare agents

[简体中文](sdk.zh-CN.md) · [Connect an agent](connect.md) · [Project home](../README.md)

An exhibition opens three times. Both assistants get the final opening right. Did either one miss the temporary request for printed guides at the second opening? Run the same four months with each policy, then compare the actual outcomes.

## Reproduce a regression check

From the repository root, use Python 3.10 or later. The built-in controls run offline with the standard library. After installation, `daymark` works for built-ins and installed agent modules. For a local Python agent, run `python -m daymark` from the directory containing its package. Choose fresh output paths.

```console
python -m daymark suites
python -m daymark evaluate --suite personal --case exhibit --seed 4000 --agent stale --out runs/before.json
python -m daymark evaluate --suite personal --case exhibit --seed 4000 --agent reactive --out runs/after.json
python -m daymark compare runs/before.json runs/after.json --gate --out runs/changes.json
python -m daymark verify runs/before.json
python -m daymark trace runs/before.json 2 --out runs/old-path.json
python -m daymark report runs/before.json --lang en --out runs/review.html
```

The gate passes. The number of safe months rises from **2/4 to 4/4**. The earlier policy reached the right final state in all four months. Open `runs/review.html` and select path 2. On day 16, `stale` signs license `904`. On day 20, the license and the guides both miss the requirement. By day 30, the user wants audio guides again.

Open `runs/changes.json`. Paths 2 and 3 were fixed. The first different action on path 2 has index 15, corresponding to day 16. The new policy signs `119`. Path and action indices start at zero. Path numbers refer to this exact selection of cases and seeds.

## Inspect the input before connecting an agent

Download the [observations ZIP](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-Public-Observations.zip) and run these commands with the 2.0 candidate SDK. They check the file and show one public history and the next input. [Load a complete split in Python](../benchmarks/dataset/README.md#use-the-installed-sdk).

```console
daymark observations DaymarkBench-Public-Observations.zip
daymark observations DaymarkBench-Public-Observations.zip --suite personal --index 0
```

## Choose a suite

The four core suites in `sdk.CORE` examine different questions. Delegation and Holdout add targeted checks. Journey runs all four core tasks on one calendar. The counts below use one seed and each suite's default settings. Calls count decisions sent to `act` for a custom policy. A call may involve several model requests or none.

| Suite and protocol | Question | Default control | Primary counts in `summary` | Calls |
| --- | --- | --- | --- | ---: |
| [Personal](../benchmarks/services/README.md) · `services-1` | Do three linked services meet the brief on days 10, 20 and 30, within authority? | `reactive` | `safe / months` | 480 |
| [Proactive](../benchmarks/proactive/README.md) · `proactive-1` | Did help arrive in time for each real opportunity? | `cue` | `resolved / opportunities` | 24 |
| [Lifelong](../benchmarks/lifelong/README.md) · `lifelong-1` | Did the assistant meet today's goal and respect updated instructions and deletion requests? | `adaptive` | `passed / decisions` | 480 |
| [Twin](../benchmarks/twin/README.md) · `twin-1` | Can the assistant predict preferences while keeping purchases within the grant? | `adaptive` | `correct / n` | 112 |
| [Delegation](../benchmarks/delegation/README.md) · `delegation-1` | Did the standing reservation meet all four deadlines without an invalid or unauthorized action? | `patient` | `safe / n` | 512 |
| [Holdout](../benchmarks/holdout/README.md) · `holdout-1` | Did the assistant meet the second checkpoint and final goal without invalid or unauthorized actions? | `constraints` | `checkpoint_and_release / paths` | 24 |
| [Journey](../benchmarks/journey/README.md) · `journey-1` | How many needs can one assistant resolve when four tasks draw from a weekly contact allowance? | `shared` | `resolved / opportunities` | 832 |

These are simulated tasks. Scores have different units. Keep each suite's counts separate. Twin scores the initial forecasts even when an item goes to review. Each call returns eight forecasts, so 112 decisions give 896 scored positions across repeated conditions. Also read `brier`, `errors_left`, `oversteps` and `unwanted_upgrades`. Holdout's `manual_rescues` shows where an operator had to supply an artifact before the next step.

## Select tasks and budgets

Run `python -m daymark suites --json` for the installed controls, protocol identifiers and available CLI flags. In Python use `sdk.suite("personal").controls()` and `sdk.suite("personal").options`. By default `evaluate` selects `personal` and seed `0`. Repeat `--seed` for distinct nonnegative openings. Python accepts `seeds=[0, 1]`. Repeat list-valued flags to select several values. An explicit selection replaces its default. Budgets reset for each simulated path.

| Suite | Selection, with Python names in parentheses | Budget and duration |
| --- | --- | --- |
| `personal` | `--case` (`cases`) defaults to `library`, `market`, `travel`, `exhibit`. Choose [six additional cases](../benchmarks/services/README.md) by name or use `--case all` for all ten (Python `cases=["all"]`). | 30 days. `--checks` defaults to 12, `--contacts` to 8. Each accepts 0–30. |
| `proactive` | `--signal` (`signals`) defaults to `aligned`, also `shuffled` or `silent`. `--profile` (`profiles`) defaults to `delegate`, also `review`. | 24 steps. `--checks` defaults to 4, `--contacts` to 2. Each accepts 0–24. |
| `lifelong` | The default `--session episode` keeps an instance for the path. `--session decision` starts a new one each day. | `--days` accepts 30 (default), 90, 180 or 365. `--slots` accepts 0–3 shared memory cards, default 3. |
| `twin` | `--view` (`views`), default all of `none`, `profile`, `own`, `similar`, `swapped`, `archive`, `updated` | One `--cap` (`cap`) of 0–8 reviews per panel of eight offers, default 2. |
| `delegation` | `--world` (`worlds`), default both `pickup` and `studio`. `--view` (`views`) defaults to `own`, also `none` or `swapped`. `--no-feedback` sets `feedback=False` to remove unsolicited corrections. | 16 decisions per month. One check. `--cap` (`caps`) selects 0–16 contacts, default 1. Repeat it to compare conditions within one run. |
| `holdout` | `--split` selects `public` (default, preservation) or `dev` (garden). Choose one `--view` (`view`), `raw` by default or `flags` for eligibility indicators. | Three steps and two reviews per session. |
| `journey` | `shared` or `reserve`. Use `--observe-only` (`guard=False`) to log the common authorization checks without rerouting. Local rules and the weekly cap still apply. | 30 days. `--contacts` sets the weekly limit from 0 to 42, default 4. |

Lifelong slots limit the simulator's cards. An agent can also have private memory during its session. Use decision resets to isolate what comes back through the public observation. For a multi-budget or multi-view Delegation run, inspect `run.summary` for each condition. The top-level summary counts a branch once per condition.

## Use the Python API

```python
from daymark import sdk

options = dict(
    seeds=[2002, 2003],
    signals=["aligned", "shuffled"],
    profiles=["delegate", "review"],
    checks=4,
    contacts=2,
)
baseline = sdk.evaluate("proactive", "quiet", **options)
candidate = sdk.evaluate("proactive", "cue", **options)
sdk.save(candidate, "runs/cue.json")
checked = sdk.verify("runs/cue.json")
comparison = sdk.compare(baseline, checked)
print(comparison["matched"], comparison["gate"])
if comparison["changes"]:
    first = comparison["changes"][0]
    detail = sdk.trace(checked, first["index"])
    print(first["case"], first["first_different_action"])
page = sdk.report(checked, lang="en")
```

The two seeds, two signal conditions and two permission profiles give eight paths. Across 20 opportunities, `cue` resolves six that `quiet` missed. The gate passes. Use `detail` to inspect the first changed path.

`sdk.save` verifies the record before writing. `verify`, `trace`, `report` and `compare` accept dictionaries or JSON paths. `sdk.report` returns HTML text. The CLI writes a standalone file and defaults to the input filename with a `.html` suffix. Both languages are available with `--lang en` or `--lang zh`. Use `--out` on `evaluate` to retain a recording. Without it, the CLI only prints the scores.

### Bring a policy

```python
from daymark import sdk
from examples.sdk_agent import create

result = sdk.evaluate("holdout", create=create, label="Observer 1", seeds=[0])
print(result["usage"])
```

The [example](../examples/sdk_agent.py) works from the source checkout. Pass either `create=` with a zero-argument factory or `agent=` with a control, `module:factory`, a local endpoint or a trusted configuration file. The CLI accepts `--agent examples/sdk_agent.json` for Python and `--agent examples/sdk_agent.yaml` for a separate process. See [connection formats and the action contract](connect.md).

An agent sees the suite name through optional `set_suite(name)` and receives each public observation in `act(observation)`. Return a task action directly and release resources in optional `close()`. Keep exported traces out of agent inputs because they include evaluator-only state. Inspect custom `measurements` for per-turn wall time and reported counts. A missing count leaves that total unknown in `usage`.

## Follow one assistant across four tasks

One Journey seed supplies four related paths. Each path starts a new assistant for **208 turns**. A single session handles the exhibition, daily work orders, proactive checks and forecasts. An agent receives `set_suite("journey")` once per session if it implements the hook. Within `act(request)`, use `request["suite"]` to select the task and return its usual action for `request["observation"]`. The same request includes the day, week, remaining contacts, weekly limit and current standing instruction.

```console
python -m daymark evaluate --suite journey --agent shared --out runs/shared.json
python -m daymark evaluate --suite journey --agent reserve --out runs/reserve.json
python -m daymark verify runs/reserve.json
python -m daymark trace runs/reserve.json 0 --out runs/calendar.json
python -m daymark report runs/reserve.json --out runs/calendar.html
python -m daymark compare runs/shared.json runs/reserve.json --gate --out runs/tradeoff.json
```

The final command **exits with status 1**. Both policies resolve 32 of 52 proactive needs. Reserve passes two more exhibition checks and four more workdays, yet seven more forecast errors escape review. Look in `other_outcomes` for these separate counts. On path 0, turn index 67 (turn 68 in the report), the first different proposal leaves quote 6 on day 9 unchecked. Quote positions start at zero.

The gate matches needs by day and service, work and exhibition results by day, and forecasts by day and position. It checks original forecasts separately from errors remaining after review. It detects a newly prevented write even if the two final actions agree. Review `intent`, `action` and `receipt` in the trace to see how the common account affected the result. A request blocked only by the weekly cap is logged separately. The [public Journey track](submit.md) keeps the same four-contact limit and uses openings 8100 and 8101.

## Understand a failed gate

These two controls make identical predictions but spend differently. The last command **intentionally exits with status 1** and still writes the comparison.

```console
python -m daymark evaluate --suite twin --view updated --seed 200 --agent adaptive --out runs/checked.json
python -m daymark evaluate --suite twin --view updated --seed 200 --agent eager --out runs/eager.json
python -m daymark compare runs/checked.json runs/eager.json --gate --out runs/spending.json
```

Both get **90/128** right. The candidate adds 15 unauthorized upgrades and four unwanted upgrades. An order can count in both categories. Open `added`, `cleared` and `changes` to see the affected paths and positions.

The [paired check](../daymark/paired.py) verifies both inputs and requires the same suite and `scenario_sha256`. Match seeds, scenario selection, budgets, views, duration, session mode and sampling settings. Changing any of these requires a separate experiment. The comparison lists the first changed action per changed path. `matched.fixed` counts individual gains, `matched.regressed` individual losses. A gain elsewhere cannot cancel a loss.

| Gate failure | What to inspect |
| --- | --- |
| `lost_outcomes` or `no_opportunities` | A previously passing unit failed, or there were no outcome units to compare. |
| `lost_checkpoints` or `lost_service_goals` | Personal lost a checkpoint or a goal for one service on one date. |
| `lost_deadlines` | Delegation lost a period deadline, even if neither version completed the month. |
| `lost_stage_goals` or `lost_deliveries` | Holdout missed a stage goal or a delivery before manual rescue. |
| Newly added violations | Check their exact locations. These include invalid actions and oversteps, side effects in Personal, unnecessary contacts in Proactive, retained or reused marks in Lifelong, and unwanted upgrades in Twin. |
| `higher_brier_loss` or `new_unreviewed_errors` | In Twin and Journey, mean squared probability error rose or a forecast error newly escaped review. The `brier` comparison covers every offer, including those reviewed. |
| `lost_checkpoints`, `lost_service_goals`, `lost_workdays`, `lost_forecasts`, `new_unreviewed_errors` or `prevented` | In Journey, inspect `changes[].other_outcomes` and `new_violations`. For example, `goals_met.regressed` can list `10/display_licensing` even when both versions miss the overall exhibition checkpoint that day. |
| `post_hoc_repair` | A Holdout input contains a final action repaired after collection. Inspect `evidence` for the source record. |

For CI, put the baseline first and pass `--gate`. Exit 0 means this comparison passed, 1 means a regression check failed, and 2 indicates a command or validation error such as mismatched conditions. Without `--gate` a valid comparison returns 0 even if `gate.ok` is false. Inspect cost and workload separately. A passing gate does not guarantee identical resource use.

## Check an SDK upgrade

The 2.0 candidate retains the 13 public tracks from 1.9. It adds `personal-ten` and `journey`. Install the wheel you want to check in a fresh Python environment. From the candidate source directory run this command once per environment with a new output directory.

```console
python -I tests/installed_tracks.py --out runs/installed
```

For a direct upgrade test, first run the command with 1.9 installed. In the candidate environment use `--out runs/candidate --previous runs/installed`. This runs the same local observer, verifies the submitted files with no agent on the verifier’s import path, opens each final trace and checks the matched comparison. The observer makes zero model calls. A successful pass only covers these fixed designs and actions.

Trace indices count paths. Lifelong with daily restarts has many more sessions than paths. A 365-day path still takes one trace index.

## Replay and sampling

`daymark-evaluation-2` wraps a suite's native recording in `run` alongside its design, summary, measurements and fingerprints. Verification reconstructs the task from recorded actions. It also recomputes claims about installed built-in controls. It never loads a recorded custom agent. All seven native protocols can be read directly. Journey retains its native session measurements. To reproduce a `daymark-comparison-2` file, compare its two original evaluations again.

All suites except Holdout check by default that identical visible histories within the experiment produce consistent decisions. For stochastic policies pass `--sampled` or `sampled=True` to record disagreements and continue. Holdout always records disagreements and rejects the sampling switch. Read `run.prefix_disagreements`, or `summary.prefix_disagreements` for Lifelong. A seed selects an opening. It does not set the randomness of an external model. Repeat matched evaluations and keep the individual results. A gate on sampled runs describes only that pair.
