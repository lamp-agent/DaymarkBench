"""Evaluate one of the predeclared GGUF files on CPU using llama-cpp-python 0.3.19."""

from hashlib import sha256
from math import isfinite
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import read_json

from . import templates
from .decisions import LETTERS

CHECKPOINTS = read_json(Path(__file__).with_name("checkpoints.json"))


def validate(tag, root):
    selected = [row for row in CHECKPOINTS if row["tag"] == tag]
    ensure(len(selected) == 1, "unknown checkpoint")
    row = selected[0]
    path = Path(root) / (tag + ".gguf")
    ensure(path.stat().st_size == row["bytes"], "weight length mismatch")
    h = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
    ensure(h.hexdigest() == row["sha256"], "weight digest mismatch")
    return path, row


def load(tag, root):
    path, row = validate(tag, root)
    import llama_cpp

    ensure(llama_cpp.__version__ == "0.3.19", "use the frozen llama-cpp-python version")
    args = {
        "n_ctx": 1536,
        "n_threads": 4,
        "n_threads_batch": 4,
        "n_gpu_layers": 0,
        "n_batch": 128,
        "seed": 0,
    }
    model = llama_cpp.Llama(model_path=str(path), chat_format="chatml", verbose=False, **args)
    meta = {
        "model": row["source"],
        "sha256": row["sha256"],
        "template": row["template"],
        "provider": "llama-cpp-python",
        "runtime": llama_cpp.__version__,
        "parameters": args,
        "template_sha256": sha256(
            Path(templates.__file__).read_text(encoding="utf-8").encode()
        ).hexdigest(),
        "revision": row["revision"],
        "format": "next-token-A-M",
    }

    def choose(system, user):
        tokens, options = templates.ids(model, row["template"], system, user)
        ensure(0 < len(tokens) < args["n_ctx"], "prompt outside context")
        ensure(all(0 <= i < model.n_vocab() for i in options), "bad token ID")
        model.reset()
        model.eval(tokens)
        # In this release with logits_all=False the scores array is not populated.
        logits = model._ctx.get_logits()
        values = [float(logits[i]) for i in options]
        ensure(len(values) == len(LETTERS) and all(map(isfinite, values)), "invalid choice scores")
        return LETTERS[values.index(max(values))], len(tokens), 1

    return meta, choose
