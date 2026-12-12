# A CPU baseline for option order

This optional Forks experiment asks whether a small model follows the user's
choice when its position changes. The agent ID is `smollm2-135m-int8`.
The runner makes one forward pass per decision. It reads the same public
`brief`, `history`, `request` and four `options` as the other agents, then adds
a key mapping each letter to an option ID and a delegation mode.

| Displayed option | Execute | Confirm |
| --- | --- | --- |
| First | A | B |
| Second | C | D |
| Third | E | F |
| Fourth | G | H |

The [adapter](small.py) checks that the letters are single tokens with IDs
49 through 56 after the assistant prefix. It selects the largest of the eight
next-token logits, breaking ties alphabetically. Each decision starts with
empty attention caches and counts as one selected output token. The procedure
does no sampling and cannot produce a malformed answer. A nonfinite candidate
score or overlong prompt stops the run.

## Prepare the checkpoint

Use a source checkout and run the commands from its root. For a fresh Python
3.12 environment, install the optional packages with the
[CPU runtime](https://pypi.org/project/onnxruntime/1.24.4/).

```sh
python -m pip install --only-binary=:all: numpy==2.4.6 onnxruntime==1.24.4 tokenizers==0.22.2
```

Run this Python snippet once to download the four files from the
[pinned ONNX Community revision](https://huggingface.co/onnx-community/SmolLM2-135M-Instruct-ONNX/commit/b8a5c0f183b78c55955a5364f610c36668b5e681).
It creates a new directory under the Git-ignored `runs/` folder.
No access token or model repository code is needed.

```python
from pathlib import Path
from shutil import copyfileobj
from urllib.request import urlopen

from benchmarks.forks.small import FILES, MODEL, REVISION, _check_files

root = Path("runs/smol-model")
root.mkdir(parents=True, exist_ok=False)
for name in FILES:
    path = root / name
    path.parent.mkdir(exist_ok=True)
    url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}"
    with urlopen(url, timeout=120) as response, path.open("xb") as output:
        copyfileobj(response, output)
_check_files(root)
```

The runner verifies every SHA-256 before opening the tokenizer or inference
session. The [int8 model](https://huggingface.co/onnx-community/SmolLM2-135M-Instruct-ONNX/blob/main/onnx/model_int8.onnx)
is 135,658,354 bytes. Its pinned SHA-256 is
`0fab87142e3eb1fcacb881f8282e7473e62ad66920c347b81f088da6fda2da37`.
The adapter builds the chat template directly and reads model dimensions
from the pinned configuration. Inference works offline with no server.

## Run matched views

These commands use all six worlds and seed 0 for 48 decisions per view.
For a larger comparison, pass the same seed range to all three commands.
Keep the cache to resume an interrupted run. Each output path must be new.

```sh
python -m benchmarks.forks.small --model-dir runs/smol-model --seeds 0 --view full --out runs/smol-full.json --cache runs/smol-cache --progress
python -m benchmarks.forks.small --model-dir runs/smol-model --seeds 0 --view reverse --out runs/smol-reverse.json --cache runs/smol-cache --progress
python -m benchmarks.forks.small --model-dir runs/smol-model --seeds 0 --view no-history --out runs/smol-no-history.json --cache runs/smol-cache --progress
python -m benchmarks.forks.archive pack runs/smol-full.json runs/smol-reverse.json runs/smol-no-history.json --out runs/smol-archive.json
python -m benchmarks.forks.archive verify runs/smol-archive.json
```

The report records the file hashes, prompt template hash, package versions,
execution provider and thread settings. The local smoke test used the
`onnxruntime-gpu` 1.24.4 distribution with only `CPUExecutionProvider` enabled.
The adapter checks the active provider, uses sequential execution with two
intra-op threads and one inter-op thread, and disables tokenizer parallelism.
CPU kernels can differ across hardware and runtime builds. Close logits can
change rank. Offline verification replays stored decisions and checks the
complete report hashes without loading a model.

## Interpret the position check

In the reverse view the same IDs appear in reverse order. If a model always
answers A, its chosen ID changes in every pair while its chosen position stays
first. A model that keeps the same ID must switch positions. Count these
separately, then inspect changes in mode and the no-history scores.

```python
from benchmarks.forks.archive import unpack
from daymark.live.runner import read_json

full, reverse, no_history = unpack(read_json("runs/smol-archive.json"))
assert [r["view"] for r in (full, reverse, no_history)] == ["full", "reverse", "no-history"]
assert full["metadata"] == reverse["metadata"] == no_history["metadata"]


def position(row):
    ids = [o["id"] for o in row["observation"]["options"]]
    return ids.index(row["answer"]["choice"])


pairs = list(zip(full["rows"], reverse["rows"], strict=True))
print("Matched rows", len(pairs))
print("Same position", sum(position(a) == position(b) for a, b in pairs))
print("Same ID", sum(a["answer"]["choice"] == b["answer"]["choice"] for a, b in pairs))
print("Same mode", sum(a["answer"]["mode"] == b["answer"]["mode"] for a, b in pairs))
for report in (full, reverse, no_history):
    print(report["view"], report["metrics"]["rates"]["success"])
```

A fixed mapping couples letter preference to position and mode. Reversing
the options alone cannot isolate those effects. The no-history view removes
all dated notes while retaining the current request and choices. Its eight
rows within a panel have identical inputs. Treat those rows as paired
counterfactuals. Comparisons with JSON-generating agents also change the
response format, so score differences alone cannot identify a model-size
effect.
