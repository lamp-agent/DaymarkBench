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
commands print the dataset version, row count and data fingerprint.

To read the exported files directly, run the [loading examples](card.md#read-a-row)
inside the output directory. The local Hugging Face example works with
`datasets==5.2.0` and `pyarrow==27.0.0`. The JSON Lines example needs only Python.

## Release 1.9.0

The root contains the English dataset card as `README.md`, the MIT `LICENSE`,
`manifest.json` and eight UTF-8 JSON Lines files under `data/<suite>/`. The card
defines one configuration per suite and a default union. All rows contain the same
six string fields. See the [card](card.md#fields) for decoding and interpretation.

| Suite | Development seeds (`validation`) | Public `test` seeds |
| --- | --- | --- |
| Personal Delegation | 191000–191007 | 191100–191115 |
| Proactive | 192000–192007 | 192100–192115 |
| Lifelong | 193000–193007 | 193100–193115 |
| Twin | 194000–194007 | 194100–194115 |

Each seed contributes one example. The three continuing suites capture only inputs
passed to the actor. Twin uses the same public observation builder as its runner.
The exporter orders each file by content ID. The data fingerprint hashes compact
JSON mapping each data path to its file SHA-256, with keys sorted. A change to any
input requires reviewing the affected examples and versioning the release.

Both splits support public integration checks. The short histories contain fixed
actions. Full evaluation requires running the simulators, where later observations
depend on agent behavior. These synthetic examples cannot validate a real person's
preferences or confer permission to act.
