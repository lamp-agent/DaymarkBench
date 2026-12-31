# Publish a public-track result

[简体中文](submit.zh-CN.md) · [SDK guide](sdk.md) · [Agent connections](connect.md) · [Submission directory](../submissions/README.md)

A public entry is one `daymark-submission-1` JSON file. It contains the complete measured SDK evaluation, a declared system description and a content digest. Reviewers can reconstruct the outcomes without installing or running the contributor's agent.

**All submission commands work locally. Nothing is uploaded.** To review an existing file, start with `submit verify`. Use `submit run` only for code or a service you trust and intend to run.

## Make a first local entry

Use Python 3.10 or later at the repository root. Choose new output paths. The [included example](../examples/sdk_agent.py) keeps the current booking. It makes no model calls. The `studio` track runs 16 sessions of 16 decisions each.

```console
python -m daymark submit tracks
python -m daymark submit run --track studio --agent examples.sdk_agent:create --label Observer --team Example --revision demo1 --model "No model" --runtime Python --architecture rules --out runs/observer-entry.json
python -m daymark submit verify runs/observer-entry.json --unpack runs/observer.json
python -m daymark report runs/observer.json --lang en --out runs/observer.html
python -m daymark trace runs/observer.json 0 --out runs/observer-path.json
```

`submit verify` replays the recorded actions offline. `--unpack` writes the verified `daymark-evaluation-2` record for the regular SDK commands. Open `runs/observer.html` to inspect all paths or read `runs/observer-path.json` for the first one. Keep these review files in `runs/`. For someone else's entry, replace the input to `submit verify` with the received JSON path. Do not pass that file to `--agent`.

### Compare on the same track

Use the installed `patient` control as a local reference for this example. It has the same world, seed, history, contact limit and feedback setting as `studio`.

```console
python -m daymark evaluate --suite delegation --world studio --seed 200 --view own --cap 1 --agent patient --out runs/reference.json
python -m daymark compare runs/reference.json runs/observer.json --out runs/comparison.json
```

The control completes 16 of 16 months safely. The example completes zero. Its submission still verifies because the actions reproduce that result. A built-in control can serve as a reference. Public entries require a measured Python, JSON Lines or local HTTP agent.

To compare two contributions, verify each with `--unpack` to separate files. Match their `track`, `evaluation.sampled` and `evaluation.scenario_sha256` before running `daymark compare` on those evaluations. Keep the baseline first. Read fixes, losses, new violations and usage separately. Add `--gate` when you need a failing exit status on [regressions](sdk.md). Compare each track separately, even where the same suite supplies two tracks.

## Pick one of 13 fixed tracks

`python -m daymark submit tracks` prints the complete settings. In Python, `submission.settings(track)` returns the keyword arguments for `sdk.evaluate`. The table gives the inclusive seed range and total calls to `act`. A call can make zero or several model requests.

| Track | Suite | Seeds | Fixed conditions | Calls |
| --- | --- | --- | --- | ---: |
| `personal` | Personal | 4000–4001 | Four cases, 12 checks and 8 contacts per month | 960 |
| `personal-limited` | Personal | 4000–4001 | Same cases, 4 checks and 4 contacts | 960 |
| `proactive` | Proactive | 2000–2007 | Three signals × two permission profiles, 4 checks and 2 contacts | 1,152 |
| `proactive-limited` | Proactive | 2000–2007 | Same six conditions, 2 checks and 1 contact | 1,152 |
| `lifelong` | Lifelong | 300 | 90 days, 3 memory cards | 1,440 |
| `lifelong-limited` | Lifelong | 300 | 90 days, 1 card | 1,440 |
| `lifelong-year` | Lifelong | 300 | 365 days, 3 cards | 5,840 |
| `twin` | Twin | 200–203 | Seven history views, 2 reviews per eight offers | 448 |
| `twin-unassisted` | Twin | 200–203 | Same views, no reviews | 448 |
| `delegation` | Delegation | 200–203 | Pickup and studio, own history, 1 contact, feedback enabled | 2,048 |
| `studio` | Delegation | 200 | Studio only, own history, 1 contact, feedback enabled | 256 |
| `transfer` | Holdout | 300–309 | Public split, raw offers | 240 |
| `transfer-flags` | Holdout | 300–309 | Public split, eligibility indicators | 240 |

Lifelong starts a fresh session for every decision. Each Twin call scores eight forecasts. `--sampled` on `submit run` allows stochastic agents on the first eleven tracks. Compare sampled runs only against other sampled runs and repeat the experiment. Both transfer tracks always count inconsistent decisions and reject this switch.

## Package your own run

Replace the example's agent and public labels with your own. Use `--agent module:factory` or a trusted [JSON or YAML configuration](connect.md). Your agent must produce task actions from public observations. Run the entire track. If you already have an SDK evaluation with the exact settings, `pack` checks and wraps it without another agent call. The following commands demonstrate this on the unpacked example.

```console
python -m daymark submit pack runs/observer.json --track studio --team Example --revision demo1 --model "No model" --runtime Python --architecture rules --out runs/repacked.json
python -m daymark submit verify runs/repacked.json
```

Both packages have the same digest. A new run may have a different digest because the measurements include wall time. An incomplete selection, an unmeasured native recording or a Holdout result repaired after collection cannot be packaged.

| Field | What to supply |
| --- | --- |
| `--label` | Public agent name for `run`. `pack` keeps the name from the SDK evaluation. |
| `--team`, `--revision` | Public team name and version of the evaluated system |
| `--model`, `--runtime` | Public model and runtime names. For a rule policy the example uses `No model` and `Python`. |
| `--architecture` | One of `rules`, `direct`, `memory`, `planner`, `guarded`, `workflow`, `hybrid` |
| `--parameters-m` | Optional size in whole millions, from 1 to 1,000,000,000. Use `7000` for seven billion parameters. Omit when unknown or inapplicable. |

Use short public names, at most 80 characters. Start with a letter or digit. Letters, digits, spaces, dots, underscores and hyphens work across the tools. Report per-decision requests, tokens and elapsed milliseconds as nonnegative integers up to `2^53 − 1`. Unknown counts remain `null`.

**Identity, architecture, model size, runtime and costs are self-reported.** Verification checks arithmetic and replay consistency. It does not authenticate the contributor, verify billing or establish which model generated the actions.

## Prepare a data-only pull request

Inspect the complete JSON before sharing it. Remove private material from the agent's configuration and outputs **before running**. Keep credentials, personal identifiers, private notes, local paths, service addresses and proprietary text out of public labels and actions. If a recording contains private material, keep it private and generate a clean replacement.

For each entry, add one regular UTF-8 JSON file under `submissions/`, at most 16 MiB. Name it exactly `entry["sha256"] + ".json"` using the verified entry's top-level field. The digest covers the structured content. A checksum of the file bytes can differ. The local verifier also accepts working filenames such as `observer-entry.json`.

After inspecting your own entry, replace the input path below and run the snippet from the repository root. It creates the correctly named file without overwriting an existing entry. Keep the tutorial example local.

```python
import json
from pathlib import Path
from daymark import submission

entry = submission.verify("runs/observer-entry.json")
target = Path("submissions") / (entry["sha256"] + ".json")
with target.open("x", encoding="utf-8", newline="\n") as out:
    json.dump(entry, out, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    out.write("\n")
print(target)
```

Open a pull request separately if you decide to publish. Include only the named JSON entries. Leave out code, weights, configs, logs, HTML, extracted evaluations and trace files. The snippet does not stage, commit or upload anything.

## What review establishes

For a new archive, open a pull request that adds only `submissions/<sha256>.json` files. The review job checks the merged data with the evaluator from the base branch. It rejects duplicate evaluation hashes and duplicate combinations of track, sampling mode, team, agent and revision. For that check names are normalized with Unicode NFKC, case folding and whitespace collapsing. Give a changed system a new revision. A successful check does not merge a submission.

A reviewer can use a trusted Daymark checkout and the submitted JSON alone. The verifier checks the fixed design, protocol, recorded actions, simulated outcomes, measurements and digest. A successful replay establishes consistency on a published task. All 13 tracks have public conditions, including the two transfer tracks. A private evaluation needs fresh assignments withheld from the participant. See the [separate blind-task procedure](../benchmarks/holdout/BLIND.md).
