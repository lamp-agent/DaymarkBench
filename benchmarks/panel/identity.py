"""Offline receipt checks for the registered providers. These are not remote attestations."""

from hashlib import sha256
from pathlib import Path

from benchmarks.digest.cpu import MODELS
from daymark.live.catalog import digest, ensure

from .gguf import CHECKPOINTS

REVISION = "bad737068ca09f71e05c051dc2bf37d7264f9bde"
FROZEN = {
    "panel/decisions.py": "a768e94a72d0fa5bebc820f82c67a1b2add43631d091d60bd82cfae297f38898",
    "panel/backends.py": "9ab0bd6e2452eb21e71658ead7f0483544ed57549d70e487477c1fafa297a78b",
    "panel/gguf.py": "2d21784a8b213758abf2e4ad3a98bc519319881d8515852191d26026d36ab999",
    "panel/templates.py": "bb6e2718d16c671afcf13a97010cdecb26c115c1dafed2cfa2052cd909f2b3be",
    "panel/checkpoints.json": "8dea44a9856242ebe578e34d4424af1d5508dfb92324d5f07800d1e40972711f",
    "digest/cpu.py": "8bf952d8fa3ab1f9f0a2858c7c72c85f0d6c1a2a3985cd2af9ea7e67a8140e1c",
}
OLLAMA = {
    "provider": "ollama",
    "model": "qwen3.8:27b",
    "sha256": "aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813",
    "think": False,
}
PANEL_OPTIONS = {"temperature": 0, "num_ctx": 4096, "num_predict": 32, "seed": 0}


def source_hash(file):
    return sha256(Path(file).read_text(encoding="utf-8").encode()).hexdigest()


def check_sources():
    for name, expected in FROZEN.items():
        ensure(
            source_hash(Path(__file__).parent.parent / name) == expected,
            f"frozen {name} differs from {REVISION}",
        )


def _version(value):
    return (
        type(value) is str
        and len(value) < 40
        and value.isascii()
        and len(value.split(".")) >= 2
        and all(x.isdecimal() for x in value.split("."))
    )


def check_qwen(meta, options, mode="json", **extra):
    ensure(
        type(meta) is dict and _version(meta.get("server")),
        "missing local model server version",
    )
    locked = {**OLLAMA, "server": meta["server"], "options": options, "format": mode, **extra}
    ensure(digest(meta) == digest(locked), "unrecognized Qwen checkpoint or generation settings")


def _onnx(tag, meta):
    model, revision, files = MODELS[tag]
    start = 49 if tag.startswith("smol") else 32
    versions = {k: meta.get(k) for k in ("numpy", "onnxruntime", "tokenizers")}
    ensure(all(_version(v) for v in versions.values()), "missing CPU runtime version")
    return {
        "model": model,
        "revision": revision,
        "model_sha256": files["onnx/model_int8.onnx"],
        "config_sha256": files["config.json"],
        "tokenizer_sha256": files["tokenizer.json"],
        "tokenizer_config_sha256": files["tokenizer_config.json"],
        "provider": "CPUExecutionProvider",
        **versions,
        "execution_mode": "sequential",
        "intra_op_threads": "4",
        "inter_op_threads": "1",
        "format": "next-token-A-M",
        "token_ids": ",".join(map(str, range(start, start + 13))),
    }


def _gguf(row):
    return {
        "model": row["source"],
        "revision": row["revision"],
        "sha256": row["sha256"],
        "provider": "llama-cpp-python",
        "runtime": "0.3.19",
        "parameters": {
            "n_ctx": 1536,
            "n_threads": 4,
            "n_threads_batch": 4,
            "n_gpu_layers": 0,
            "n_batch": 128,
            "seed": 0,
        },
        "template": row["template"],
        "template_sha256": FROZEN["panel/templates.py"],
        "format": "next-token-A-M",
    }


def identify(meta):
    """Return the tag and inclusive token limits for this exact inference method."""
    check_sources()
    ensure(type(meta) is dict, "bad model metadata")
    name = meta.get("model")
    if name == OLLAMA["model"]:
        check_qwen(meta, PANEL_OPTIONS, "choice-schema")
        return "q27", PANEL_OPTIONS["num_ctx"] - PANEL_OPTIONS["num_predict"] - 1, 32
    for tag, (model, *_) in MODELS.items():
        if name == model:
            ensure(digest(meta) == digest(_onnx(tag, meta)), "different ONNX files or runtime")
            return tag, 8192 if tag.startswith("smol") else 32768, 1
    for row in CHECKPOINTS:
        if name == row["source"]:
            ensure(digest(meta) == digest(_gguf(row)), "different GGUF files or runtime")
            return row["tag"], 1535, 1
    raise ValueError("checkpoint outside the registered panel")
