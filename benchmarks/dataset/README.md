# DaymarkBench public dataset

[中文](README.zh-CN.md) · [Hugging Face dataset card and loading examples](card.md)

The exporter builds an uploadable, data-only directory using the Python 3.10+ standard
library. It runs locally from this source checkout. No accounts, models or external data
are required.

```sh
python -m benchmarks.dataset --out daymark-public
python -m benchmarks.dataset --verify daymark-public
```

Choose a new output directory. The first command creates and verifies it. The second
rebuilds the release in memory and requires exactly the original paths and bytes.
Run it on a clean export before adding repository metadata or local caches. Both
commands print the version, row counts and both the complete and original data fingerprints.

To read the exported files directly, run the [loading examples](card.md#read-a-row)
inside the output directory. The JSON Lines example needs only Python. Local loading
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
