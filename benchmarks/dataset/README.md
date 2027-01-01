# DaymarkBench public dataset

[中文](README.zh-CN.md) · [Dataset card and local loading examples](card.md)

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

## Use the installed SDK

With the [2.0 candidate wheel](https://github.com/lamp-agent/DaymarkBench/releases/download/v2.0.0rc1/daymarkbench-2.0.0rc1-py3-none-any.whl) installed, these commands verify the original ZIP, print counts and show the first Personal example. Add `--json` to the first command to read the inventory as JSON.

```console
daymark observations DaymarkBench-Public-Observations.zip
daymark observations DaymarkBench-Public-Observations.zip --suite personal --index 0
```

```python
from daymark.observations import describe, load

archive = "DaymarkBench-Public-Observations.zip"
print(describe(archive)["rows_per_split"])
examples = load(archive, suite="personal", split="validation")
print(len(examples), examples[0]["observation"]["day"])
```

The example prints 10 and day 2. The SDK decodes `context` and `observation` into a list and a dictionary. It keeps the ID, suite, protocol and split. Start a new session per row. Without a suite the order is alphabetical by suite, then file order. The default split is `validation`. Use `split="test"` for the public test set.

The SDK checks the entire ZIP against the known 1.9.0 and 2.0.0rc1 release hashes before reading it. A re-packed archive has different bytes. Use the original download for this check. The four older suites retain all 96 examples. Use the [simulator](../../docs/sdk.md) to score a policy on the consequences of its actions.

## Rebuild from source

Run the following commands from the root of the matching source release. The exporter
uses only Python’s standard library and runs offline without accounts, models or external data.

```sh
python -m benchmarks.dataset --out daymark-public
python -m benchmarks.dataset --verify daymark-public
```

Choose a new output directory. The first command creates and verifies it. The second
rebuilds the release in memory and requires exactly the original paths and bytes.
Run it on a clean export before adding repository metadata or local caches. Both
commands print the version, row counts and both the complete and original data fingerprints.

To read individual JSON Lines files or use Hugging Face Datasets, run the
[loading examples](card.md#read-a-row) inside the extracted ZIP or export directory.
The JSON Lines example needs only Python. Local loading
with `datasets==5.2.0` and `pyarrow==27.0.0` reproduced all 174 rows through the
default configuration and through the seven individual configurations.

## Release candidate 2.0.0rc1

The root contains the English dataset card as `README.md`, the MIT `LICENSE`,
`manifest.json` and 14 UTF-8 JSON Lines files under `data/<suite>/`. The card
defines seven suite configurations and a `default` union. Each of the **174 rows**
keeps the six string fields of [`public-observations-1`](card.md#fields).

| Configuration | Development seeds | Public test seeds | Validation rows | Test rows |
| --- | --- | --- | ---: | ---: |
| `delegation` | 191000–191007 | 191100–191115 | 8 | 16 |
| `proactive` | 192000–192007 | 192100–192115 | 8 | 16 |
| `lifelong` | 193000–193007 | 193100–193115 | 8 | 16 |
| `twin` | 194000–194007 | 194100–194115 | 8 | 16 |
| `personal` | 195000–195009 | 195100–195119 | 10 | 20 |
| `journey` | 196000–196007 | 196100–196115 | 8 | 16 |
| `holdout` | 197000–197007 | 197100–197115 | 8 | 16 |
| `default` | All seven | All seven | **58** | **116** |

Personal covers ten service cases with one read on day 1 and its result on day 2.
Journey includes nine earlier decisions before the first proactive request on day 4.
Holdout uses only the initial raw request of the publicly available `dev` and `public`
families. See [selection rules](card.md#what-the-new-examples-contain) for details.

## Compatibility with 1.9.0

The first four configurations match all eight JSON Lines files in the 1.9.0
GitHub release byte for byte, including 96 content IDs. Each seed contributes
one example. The exporter captures public actor inputs and uses Twin's public
observation builder for its one-shot requests. Each file is sorted by content ID.

The manifest now stores `rows_per_suite[suite][split]` because suite sizes differ.
Version 1.9.0 used `rows_per_suite[split]` for every suite. Use
`rows_per_split[split]` for totals. Each fingerprint hashes a sorted compact JSON
map of relative data paths to file SHA-256 values.

| Manifest field | Data SHA-256 |
| --- | --- |
| `legacy.data_sha256` | `740b8045ddbad68599f286b4af355db4147e362ff47cc56a69c3bc8056483984` |
| `data_sha256` | `737b269bee3459ed84bdd394a351a6363d7cb1076332d634d4b9c20db748e473` |

Both splits support public integration checks. The short histories contain fixed
actions. Full evaluation requires running the simulators, where later observations
depend on agent behavior. These synthetic examples cannot validate a real person's
preferences or confer permission to act.
