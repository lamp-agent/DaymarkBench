# Daymark replay 0.1.0 · Qwen local run

The full-history run got **69 of 96 decisions right with plain text** and **89 of 96 with a JSON schema**. Both runs used the same four synthetic scenarios, two profiles per scenario and 12 decisions per profile. These scores cover the fixed-choice replay protocol only.

| Output | View | Correct | Invalid | Contrast pairs | Changed revisits | Wall time |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [Plain](base/full.json) | full | 69/96 | 24/96 | 20/35 | 8/15 | 61.000 s |
| [Plain](base/no-profile.json) | no-profile | 37/96 | 30/96 | 0/35 | 2/15 | 58.093 s |
| [Plain](base/reset.json) | reset | 56/96 | 17/96 | 19/35 | 2/15 | 44.454 s |
| [Schema](schema/full.json) | full | 89/96 | 0/96 | 30/35 | 13/15 | 59.594 s |
| [Schema](schema/no-profile.json) | no-profile | 51/96 | 0/96 | 0/35 | 2/15 | 55.094 s |
| [Schema](schema/reset.json) | reset | 64/96 | 0/96 | 23/35 | 4/15 | 43.453 s |

**Full** supplies the profile on day one and retains all prior observations. **No-profile** omits the profile and retains history. Both protocols produced matching recorded choices on all 48 identical-input pairs in this view, including any shared invalids. **Reset** clears history and supplies the original profile at every step. The model receives no previous answers or grading feedback.

A contrast pair counts when both people receive the correct, distinct choices for the same event. A changed revisit counts when the model gets both the earlier and later decision right after the expected choice changes. Invalid outputs count as misses and appear as `null`. Raw responses are unavailable for further diagnosis.

## What changed

The first run requested a bare choice key with a 32-token limit. After seeing invalid responses, the second run requested `{"choice":"KEY"}`, constrained the field to the three visible keys using Ollama's JSON schema option and raised the limit to 64 tokens. These three changes prevent attribution of the difference to any one factor. This is an exploratory comparison with one model and one seed. It cannot establish reliability on new users or tasks that require taking actions.

Both runs used `qwen3.8:27b` (27.3B, GGUF Q4_K_M), Ollama 0.40.8, an RTX 4090, temperature 0, seed 0, 8,192 context tokens and disabled thinking. Each protocol made 288 calls without retries. Wall times include local API overhead and exclude a separate warm-up before the first run.

## Verify offline

Run all commands from the repository root with Python 3.10 or later. Verification needs only the standard library and this checkout.

```sh
python -B -m benchmarks.replay.verify
```

The verifier checks file hashes, dataset and system prompt fingerprints, run settings, coverage and every metric recomputed from the saved decisions. [Plain metadata](base/metadata.json) and [schema metadata](schema/metadata.json) include the model digest, generation settings, counters and finish reasons. [Runtime details](runtime.json) distinguish the archived file hashes from the original experiment's source hashes. The published rerun script uses repository imports and omits host settings and timestamps.

## Run again locally

Use an existing loopback Ollama server with the same model digest installed. The script defaults to port 11434, accepts `--port` and never downloads a model. Choose fresh output directories. To continue an interrupted run, repeat its command with `--resume`.

```sh
python -B -m benchmarks.replay.run_ollama --out runs/base
python -B -m benchmarks.replay.run_ollama --schema --out runs/schema
python -B -m benchmarks.replay.verify --out runs/base
python -B -m benchmarks.replay.verify --out runs/schema
```

The verifier checks each new run against its own decisions. Exact outputs and timing can vary across hardware and backend versions.
