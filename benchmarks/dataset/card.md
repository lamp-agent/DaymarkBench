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
- config_name: personal
  data_files:
  - split: validation
    path: data/personal/validation.jsonl
  - split: test
    path: data/personal/test.jsonl
- config_name: journey
  data_files:
  - split: validation
    path: data/journey/validation.jsonl
  - split: test
    path: data/journey/test.jsonl
- config_name: holdout
  data_files:
  - split: validation
    path: data/holdout/validation.jsonl
  - split: test
    path: data/holdout/test.jsonl
---

# DaymarkBench Public Observations

**Version 2.0.0rc1 · 174 synthetic examples · MIT**

What does a personal agent see when a new request interrupts an existing plan?
Each row shows one decision point, including the observations and actions that led to it.
Use these examples to build an input adapter, inspect histories or check how a prompt
handles permission and budget changes.

Both splits are public. Run the [DaymarkBench simulators](https://github.com/lamp-agent/DaymarkBench)
to score an agent. The examples stop before a new action and contain no answer key.
Different actions can change later bookings, replies and remaining budgets.
A static replay of the same history cannot measure those effects.

## Read directly from the release ZIP

[Download DaymarkBench-Public-Observations.zip](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-Public-Observations.zip)
from the **v2.0.0rc1** GitHub release. Compare the SHA-256 of the whole ZIP with
its entry in the [release checksums](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/DaymarkBench-2.0.0rc1-SHA256SUMS.txt).
The manifest’s `data_sha256` covers the data files, so its value differs from the ZIP checksum.

Run this example in the download folder with Python 3.10 or later. It reads **58 validation**
and **116 public test** examples without extracting the ZIP or installing any packages.

```python
import json
from zipfile import ZipFile

with ZipFile("DaymarkBench-Public-Observations.zip") as archive:
    manifest = json.loads(archive.read("manifest.json"))
    if manifest["version"] != "2.0.0rc1":
        raise ValueError("Expected DaymarkBench 2.0.0rc1")
    rows = {"validation": [], "test": []}
    for suite in manifest["protocols"]:
        for split, batch in rows.items():
            with archive.open(f"data/{suite}/{split}.jsonl") as stream:
                batch.extend(json.loads(line) for line in stream)

counts = {split: len(batch) for split, batch in rows.items()}
assert counts == manifest["rows_per_split"] == {"validation": 58, "test": 116}
print(counts)
row = rows["validation"][0]
turns = json.loads(row["context_json"])
current = json.loads(row["observation_json"])
```

Use `turns` for the earlier observations and actions and `current` for the next decision.
Each row starts a separate session.

## Configurations and splits

| Configuration | Example decision | Validation | Public test |
| --- | --- | ---: | ---: |
| `delegation` | Day 8 of a studio or pickup reservation, after four `keep` actions | 8 | 16 |
| `proactive` | First bulletin after tick 0, with earlier ticks spent waiting | 8 | 16 |
| `lifelong` | Day 4 of a recurring parcel, desk and print schedule, after three `keep` actions | 8 | 16 |
| `twin` | Eight hypothetical offers with settled purchase history and a review budget | 8 | 16 |
| `personal` | Day 2 of a service case, with the result of a read-only check | 10 | 20 |
| `journey` | First proactive turn on day 4, with three contacts left this week | 8 | 16 |
| `holdout` | First raw operation in a public garden or preservation case | 8 | 16 |
| `default` | Union of the seven configurations above | 58 | 116 |

Develop on `validation` and use `test` for a second public check. The default configuration
reads the same files as the individual configurations. There is no training split.
Templates and service rules recur across splits. Each example comes from a distinct public seed.

### What the new examples contain

- **Personal** uses protocol `services-1`. The ten cases are `library`, `market`,
  `travel`, `exhibit`, `campus`, `roster`, `energy`, `newsletter`, `pantry` and
  `expenses`. Each has one validation row and two test rows. On day 1 the assistant
  runs `check` on the alphabetically last service name in the public menu.
  The day 2 input includes that service's public snapshot.
- **Journey** uses `journey-1`. Each input wraps a task in `observation`, alongside
  its `suite`, day, week, shared allowance and instructions. The nine earlier turns
  use `wait` for Personal and `keep` for Lifelong. On day 2 a fixed Twin action
  assigns 0.5 to each offer, requests review of index 0 and buys no upgrades.
  That review spends one of four weekly contacts before the proactive task starts.
- **Holdout** uses `holdout-1`. Validation draws from the public `dev` family
  (garden), test from the `public` family (preservation). Only the first `raw`
  request appears, before any response, feedback or later stage. No eligibility
  flags or private evaluation material are included.

## Read a row

After extracting the ZIP or exporting from source, open the directory containing
`manifest.json`. Use Python's standard library to read an individual JSON Lines file.

```python
import json
from pathlib import Path

path = Path("data/journey/validation.jsonl")
with path.open(encoding="utf-8") as stream:
    row = json.loads(next(stream))

turns = json.loads(row["context_json"])
current = json.loads(row["observation_json"])
assert len(turns) == 9
print(turns[4]["action"]["review"])  # [0]
print(current["day"], current["suite"], current["contacts_left"])  # 4 proactive 3
```

With Hugging Face Datasets installed, load a local configuration by name.

```python
from pathlib import Path
from datasets import load_dataset

root = str(Path.cwd())
all_suites = load_dataset(root, name="default")
assert len(all_suites["validation"]) == 58
assert len(all_suites["test"]) == 116
personal = load_dataset(root, name="personal", split="validation")
assert len(personal) == 10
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
| `context_json` | Chronological array of earlier `{observation, action}` objects. Empty for Twin and Holdout |
| `observation_json` | Current public input, before a new action |

Earlier actions reproduce a fixed history. They carry no recommendation.
Instructions may appear only in the first turn. In Lifelong, `label` is a public instruction
about a fictional parcel mark. In Twin, `history[].accepted` describes a settled past purchase.
The decisions for the eight current offers are withheld.

## Generation and limits

The DaymarkBench contributors generated the examples from seven deterministic simulators.
All requests, receipts, service IDs and parcel marks are fictional. The export reads no
personal records, survey responses or private evaluation items. Its short histories and
fixed action patterns do not represent typical user behavior. Twin simulates hypothetical
choices and cannot establish accuracy for a real person or authority to act on their behalf.

Version `2.0.0rc1` keeps schema `public-observations-1`. All eight JSON Lines files
from version `1.9.0` are byte-identical, preserving all 96 original IDs.
The [exporter](https://github.com/lamp-agent/DaymarkBench/tree/main/benchmarks/dataset)
defines the public seed ranges, selection rules and exact regeneration check. Each JSON
record uses UTF-8, sorted keys and compact separators. Lines end with LF. The release
includes the MIT license and a manifest with counts, protocols and SHA-256 checksums.
Read `rows_per_suite[suite][split]` for individual counts and `rows_per_split[split]`
for the union. The previous version used a single pair of counts for every suite.

## Check a local copy

This checks all 14 data files, the card and the license against the bundled manifest.
Use a trusted copy of the exporter for independent regeneration.

```python
from hashlib import sha256
import json
from pathlib import Path

manifest = json.loads(Path("manifest.json").read_text(encoding="utf-8"))
paths = [Path("README.md"), Path("LICENSE"), *Path("data").glob("*/*.jsonl")]
hashes = {p.as_posix(): sha256(p.read_bytes()).hexdigest() for p in paths}
assert hashes == manifest["sha256"]


def fingerprint(files):
    encoded = json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


data = {k: v for k, v in hashes.items() if k.startswith("data/")}
legacy = {k: v for k, v in data.items() if k.split("/")[1] in manifest["legacy"]["suites"]}
assert fingerprint(data) == manifest["data_sha256"]
assert fingerprint(legacy) == manifest["legacy"]["data_sha256"]
```
