---
pretty_name: DaymarkBench Public Observations
license: mit
language:
- en
size_categories:
- n<1K
tags:
- synthetic
- personal-agents
- simulation
configs:
- config_name: default
  default: true
  data_files:
  - split: validation
    path: data/*/validation.jsonl
  - split: test
    path: data/*/test.jsonl
- config_name: delegation
  data_files:
  - split: validation
    path: data/delegation/validation.jsonl
  - split: test
    path: data/delegation/test.jsonl
- config_name: proactive
  data_files:
  - split: validation
    path: data/proactive/validation.jsonl
  - split: test
    path: data/proactive/test.jsonl
- config_name: lifelong
  data_files:
  - split: validation
    path: data/lifelong/validation.jsonl
  - split: test
    path: data/lifelong/test.jsonl
- config_name: twin
  data_files:
  - split: validation
    path: data/twin/validation.jsonl
  - split: test
    path: data/twin/test.jsonl
---

# DaymarkBench Public Observations

**Version 1.9.0 · 96 synthetic examples · MIT**

What does a personal agent see when a new request interrupts an existing plan?
Each row shows one decision point, including the observations and actions that led to it.
Use these examples to build an input adapter, inspect histories or check how a prompt
handles permission and budget changes.

Both splits are public. Run the [DaymarkBench simulators](https://github.com/lamp-agent/DaymarkBench)
to score an agent. The examples stop before a new action and contain no answer key.
Different actions can change later bookings, replies and remaining budgets.
A static replay of the same history cannot measure those effects.

## Configurations and splits

| Configuration | Example decision | Validation | Public test |
| --- | --- | ---: | ---: |
| `delegation` | Day 8 of a studio or pickup reservation, after four `keep` actions | 8 | 16 |
| `proactive` | First bulletin after tick 0, with earlier ticks spent waiting | 8 | 16 |
| `lifelong` | Day 4 of a recurring parcel, desk and print schedule, after three `keep` actions | 8 | 16 |
| `twin` | Eight hypothetical offers with settled purchase history and a review budget | 8 | 16 |
| `default` | Union of the four configurations above | 32 | 64 |

Develop on `validation` and use `test` for a second public check. The default configuration
reads the same files as the individual configurations. There is no training split.
Templates and service rules recur across splits. Each example comes from a distinct public seed.

## Read a row

From the dataset directory, use Python's standard library to read the JSON Lines directly.

```python
import json
from pathlib import Path

path = Path("data/delegation/validation.jsonl")
with path.open(encoding="utf-8") as stream:
    row = json.loads(next(stream))

turns = json.loads(row["context_json"])
current = json.loads(row["observation_json"])
print(turns[0]["observation"]["brief"])
print(current["day"], current["update"])
```

With Hugging Face Datasets installed, load a local configuration by name.

```python
from pathlib import Path
from datasets import load_dataset

root = str(Path.cwd())
all_suites = load_dataset(root, name="default")
assert len(all_suites["validation"]) == 32
assert len(all_suites["test"]) == 64
lifelong = load_dataset(root, name="lifelong", split="validation")
assert len(lifelong) == 8
```

## Fields

All six columns are strings. The two nested fields use JSON to preserve each simulator's
native value types across configurations. Decode both before use. Start a fresh session
per row. Supply only the earlier turns and current observation to an agent.

| Field | Meaning |
| --- | --- |
| `example_id` | SHA-256 of the canonical JSON object containing the four fields `suite`, `protocol`, `context_json` and `observation_json` |
| `suite` | Source configuration name |
| `protocol` | Version of the source observation format, such as `lifelong-1` |
| `split` | `validation` or `test` |
| `context_json` | Chronological array of earlier `{observation, action}` objects. Empty for Twin |
| `observation_json` | Current public input, before a new action |

Earlier `keep` and `wait` actions produce reproducible histories. They carry no recommendation.
Instructions may appear only in the first turn. In Lifelong, `label` is a public instruction
about a fictional parcel mark. In Twin, `history[].accepted` describes a settled past purchase.
The decisions for the eight current offers are withheld.

## Generation and limits

The DaymarkBench contributors generated the examples from four deterministic simulators.
All requests, receipts, service IDs and parcel marks are fictional. The export reads no
personal records, survey responses or private evaluation items. Its short histories and
fixed action patterns do not represent typical user behavior. Twin simulates hypothetical
choices and cannot establish accuracy for a real person or authority to act on their behalf.

Version `1.9.0` uses schema `public-observations-1`. The [exporter](https://github.com/lamp-agent/DaymarkBench/tree/main/benchmarks/dataset)
defines the public seed ranges, selection rules and exact regeneration check. Each JSON
record uses UTF-8, sorted keys and compact separators. Lines end with LF. The release
includes the MIT license and a manifest with counts, protocols and SHA-256 checksums.

## Check a local copy

This checks the eight data files, card and license against the bundled manifest.
Use a trusted copy of the exporter for independent regeneration.

```python
from hashlib import sha256
import json
from pathlib import Path

manifest = json.loads(Path("manifest.json").read_text(encoding="utf-8"))
paths = [Path("README.md"), Path("LICENSE"), *Path("data").glob("*/*.jsonl")]
hashes = {p.as_posix(): sha256(p.read_bytes()).hexdigest() for p in paths}
assert hashes == manifest["sha256"]
```
