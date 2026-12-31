"""Verify or explicitly fetch pinned INT8 files. Scoring always runs offline on CPU."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from benchmarks.forks import small
from daymark.live.catalog import ensure

_WEIGHTS = "onnx/model_int8.onnx"
_PROVIDER = "CPUExecutionProvider"
_LETTERS = "ABCDEF"
_SUFFIX = "<|im_start|>assistant\n"
MODELS = {
    "smol135": (small.MODEL, small.REVISION, small.FILES.copy()),
    "smol360": (
        "onnx-community/SmolLM2-360M-Instruct-ONNX",
        "fe7c7db4c8921c9e3fa1c65cfd296fb3b1b1a8f9",
        {
            **small.FILES,
            "config.json": "74c6493e7352434a031c0e2bd55a015ef90ac25d549ca1dcc7972a6731459456",
            _WEIGHTS: "5ee6c8dc6791050d8779687a16c8167643a234e00ea41e06a92e05f88003dbb3",
        },
    ),
    "qwen05": (
        "onnx-community/Qwen2.5-0.5B-Instruct-ONNX",
        "aaabb83c90b732de9a0b4408002d099d92969cd1",
        {
            "config.json": "880c93c0b3ad8f989428075fac085714ac59e1357016b66d5231f6ec43150bd2",
            "tokenizer_config.json": "c9ad3f4884f00d2b2726a41fcaa27e12f457b3172340d3d2165b79eae27117cf",
            "tokenizer.json": "29503e9663ee5b7f65e04bb44f7225f2607fcd7995d7803632f42156db47ecfe",
            _WEIGHTS: "81513698aadae10741b830c5951185be0f6ca0b4429bc6317b309c8174c17dda",
        },
    ),
    "qwen15": (
        "onnx-community/Qwen2.5-1.5B-Instruct",
        "d54957e3af1be04546436e874a60fe386041b244",
        {
            "config.json": "215eb99c4955b0c42ea9f6e0980d922c228950c5dbc09bde6dc451fbba4d21f3",
            "tokenizer_config.json": "6a14243f0ae04884e597b3f032c05e15de9f417318fdcac24ab4e2680e691430",
            "tokenizer.json": "a8506e7111b80c6d8635951a02eab0f4e1a8e4e5772da83846579e97b16f61bf",
            _WEIGHTS: "ee8364373c6fb35644c67fd8127cbee6c3d98ac889f8bb32ea4ac04a29650787",
        },
    ),
}


def _verify(stream, name, expected, output=None):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(chunk)
        if output is not None:
            output.write(chunk)
    ensure(h.hexdigest() == expected, f"SHA-256 mismatch for {name}")


def _prepare(tag, root, fetch=False):
    ensure(tag in MODELS, "unknown model")
    model, revision, files = MODELS[tag]
    missing = []
    for name, expected in files.items():
        path = root / name
        if fetch and not path.exists():
            missing.append(name)
        else:
            with path.open("rb") as stream:
                _verify(stream, name, expected)
    for name in missing:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{model}/resolve/{revision}/{name}"
        with TemporaryDirectory(dir=path.parent) as tmp:
            staged = Path(tmp) / "download"
            with urlopen(url, timeout=120) as stream, staged.open("xb") as out:
                ensure(stream.geturl().startswith("https://"), "expected HTTPS download")
                _verify(stream, name, files[name], out)
            # Publish the verified file atomically without overwriting an existing entry.
            os.link(staged, path)
    return model, revision, files


def _letters(tokenizer, alphabet=_LETTERS):
    prefix = tokenizer.encode(_SUFFIX, add_special_tokens=False).ids
    ids = []
    for letter in alphabet:
        tokens = tokenizer.encode(_SUFFIX + letter, add_special_tokens=False).ids
        ensure(
            len(tokens) == len(prefix) + 1 and tokens[:-1] == prefix, "expected one answer token"
        )
        ids.append(tokens[-1])
    ensure(len(set(ids)) == len(alphabet), "answer tokens must be distinct")
    return ids


def load(tag, root, *, alphabet=_LETTERS, threads=2):
    """Return score(prompt) and path-independent metadata after checking all files."""
    root = Path(root)
    model, revision, files = _prepare(tag, root)
    os.environ.update(
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        TOKENIZERS_PARALLELISM="false",
    )
    import numpy as np
    import onnxruntime as ort
    import tokenizers

    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    dim = config.get("head_dim") or config["hidden_size"] // config["num_attention_heads"]
    tokenizer = tokenizers.Tokenizer.from_file(str(root / "tokenizer.json"))
    ensure(type(threads) is int and threads > 0, "expected positive CPU thread count")
    letters = _letters(tokenizer, alphabet)
    options = ort.SessionOptions()
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    options.enable_cpu_mem_arena = False
    options.enable_mem_pattern = False
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    session = ort.InferenceSession(str(root / _WEIGHTS), options, providers=[_PROVIDER])
    ensure(session.get_providers() == [_PROVIDER], "expected CPU execution only")
    inputs = {i.name for i in session.get_inputs()}
    metadata = {
        "model": model,
        "revision": revision,
        "model_sha256": files[_WEIGHTS],
        "config_sha256": files["config.json"],
        "tokenizer_sha256": files["tokenizer.json"],
        "tokenizer_config_sha256": files["tokenizer_config.json"],
        "provider": _PROVIDER,
        "numpy": np.__version__,
        "onnxruntime": ort.__version__,
        "tokenizers": tokenizers.__version__,
        "execution_mode": "sequential",
        "intra_op_threads": str(threads),
        "inter_op_threads": "1",
        "format": f"next-token-{alphabet[0]}-{alphabet[-1]}",
        "token_ids": ",".join(map(str, letters)),
    }

    def score(prompt):
        ids = tokenizer.encode(prompt, add_special_tokens=False).ids
        n = len(ids)
        ensure(0 < n <= config["max_position_embeddings"], "prompt outside context window")
        empty = np.empty((1, config["num_key_value_heads"], 0, dim), np.float32)
        feed = {
            "input_ids": np.asarray([ids], dtype=np.int64),
            "attention_mask": np.ones((1, n), dtype=np.int64),
        }
        if "position_ids" in inputs:
            feed["position_ids"] = np.arange(n, dtype=np.int64)[None, :]
        for layer in range(config["num_hidden_layers"]):
            for part in ("key", "value"):
                feed[f"past_key_values.{layer}.{part}"] = empty
        logits = session.run(["logits"], feed)[0]
        values = logits[0, -1, letters].tolist()
        ensure(
            len(values) == len(letters) and all(map(math.isfinite, values)),
            "invalid candidate logits",
        )
        return values, n

    return score, metadata


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--model", required=True, choices=MODELS)
    cli.add_argument("--model-dir", required=True, type=Path)
    cli.add_argument("--fetch", action="store_true", help="download missing pinned files")
    args = cli.parse_args(argv)
    try:
        model, revision, files = _prepare(args.model, args.model_dir, args.fetch)
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
    print(f"Verified {len(files)} files for {model} at {revision}.")


if __name__ == "__main__":
    main()
