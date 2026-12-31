"""CPU-only forward passes. The optional llama_cpp package is imported only on a cache miss."""

import ctypes
from array import array
from hashlib import sha256
from math import isfinite
from time import perf_counter_ns

from daymark.live.catalog import digest, ensure

from . import templates
from .decisions import LETTERS

BLOCK = 128
LENGTHS = (392, 375, 256, 337, 194)
SAVED = (0, 256, 128, 128, 0)
SETTINGS = {
    "n_ctx": 1536,
    "n_batch": BLOCK,
    "n_ubatch": BLOCK,
    "n_threads": 4,
    "n_threads_batch": 4,
}
FLAGS = ("hybrid", "recurrent", "diffusion", "has_memory")
PROBE_ERRORS = (
    ValueError,
    RuntimeError,
    AssertionError,
    IndexError,
    OverflowError,
    TypeError,
    OSError,
)


def native_settings(model, api):
    ctx, handle = model._ctx.ctx, model._model.model
    ensure(not model._logits_all and model.n_batch == BLOCK, "unexpected logits or batch settings")
    return {
        **{k: getattr(api, "llama_" + k)(ctx) for k in SETTINGS},
        "architecture": model.metadata.get("general.architecture", ""),
        "vocab": model.n_vocab(),
        "hybrid": api.llama_model_is_hybrid(handle),
        "recurrent": api.llama_model_is_recurrent(handle),
        "diffusion": api.llama_model_is_diffusion(handle),
        "swa": api.llama_model_n_swa(handle),
        "has_memory": model._ctx.memory is not None,
    }


def supported(native):
    ensure(
        set(native) == {*SETTINGS, *FLAGS, "architecture", "vocab", "swa"}
        and all(type(native[k]) is int and native[k] == v for k, v in SETTINGS.items())
        and all(type(native[k]) is bool for k in FLAGS)
        and type(native["vocab"]) is int
        and native["vocab"] >= len(LETTERS)
        and type(native["swa"]) is int
        and native["swa"] >= 0
        and type(native["architecture"]) is str,
        "unexpected GGUF runtime",
    )
    return (
        native["architecture"] in {"llama", "granite", "qwen2", "qwen3", "olmo2"}
        and not (native["hybrid"] or native["recurrent"] or native["diffusion"] or native["swa"])
        and native["has_memory"]
    )


def aligned(previous, tokens):
    """Leave the final full or partial batch in the suffix to produce fresh logits."""
    limit = min(len(previous), len(tokens) - 1)
    for i in range(limit):
        if previous[i] != tokens[i]:
            limit = i
            break
    return limit // BLOCK * BLOCK


class Forward:
    """One exclusive context. Reuse can only be disabled within a session."""

    def __init__(self, model, api, enabled):
        self.model, self.api = model, api
        self.enabled = enabled
        self.started = False

    def _range(self, n):
        memory = self.model._ctx.memory
        return (
            self.api.llama_memory_seq_pos_min(memory, 0) == 0
            and self.api.llama_memory_seq_pos_max(memory, 0) == n - 1
        )

    def _trim(self, keep):
        m = self.model
        try:
            return (
                self._range(m.n_tokens)
                and m._ctx.kv_cache_seq_rm(0, keep, -1)
                and self._range(keep)
            )
        except (RuntimeError, AssertionError, ValueError, OSError):
            return False

    def eval(self, tokens):
        m = self.model
        ensure(0 < len(tokens) < SETTINGS["n_ctx"], "prompt outside context")
        keep, fallback = 0, False
        if self.enabled and self.started:
            keep = aligned(m.input_ids[: m.n_tokens], tokens)
        self.started = False
        if keep and not self._trim(keep):
            # No new forward pass has happened yet. Never retry a real decode or a bad score.
            self.enabled, keep, fallback = False, 0, True
        if keep:
            m.n_tokens = keep
        else:
            m.reset()
        # In 0.3.19 eval also removes [n_tokens, end) before decoding the suffix.
        m.eval(tokens[keep:])
        ensure(m.n_tokens == len(tokens), "incomplete forward pass")
        self.started = True
        return keep, fallback


def _synthetic(model):
    def sequence(word):
        text = " ".join(f"{word} pattern {i} on painted clay." for i in range(90))
        return model.tokenize(text.encode(), add_bos=False, special=True)

    a, b, c, d = map(sequence, ("Indigo", "Saffron", "Marble", "Frost"))
    first = a[:392]
    second = first[:279] + b[:96]
    third = second[:256]
    fourth = third[:188] + c[:149]
    fifth = fourth[:103] + d[:91]
    seqs = [first, second, third, fourth, fifth]
    ensure(tuple(map(len, seqs)) == LENGTHS, "short synthetic token sequence")
    return seqs


def _vector(model):
    pointer = model._ctx.get_logits()
    ensure(bool(pointer), "missing test logits")
    raw = ctypes.string_at(pointer, 4 * model.n_vocab())
    ensure(all(map(isfinite, array("f", raw))), "nonfinite test vector")
    return raw


def _compare(model, api):
    seqs = _synthetic(model)
    cold, cached = Forward(model, api, False), Forward(model, api, True)
    references, checks = [], []
    for tokens in seqs:
        cold.eval(tokens)
        references.append(_vector(model))
    for tokens, reference in zip(seqs, references, strict=True):
        kept, _ = cached.eval(tokens)
        actual = _vector(model)
        checks.append(
            {
                "tokens": len(tokens),
                "ids_sha256": digest(tokens),
                "reused": kept,
                "cold_sha256": sha256(reference).hexdigest(),
                "aligned_sha256": sha256(actual).hexdigest(),
                "equal": actual == reference,
            }
        )
    return checks


def passed(checks):
    return all(c["equal"] for c in checks) and tuple(c["reused"] for c in checks) == SAVED


def preflight(model, api):
    start = perf_counter_ns()
    native = native_settings(model, api)
    checks, status, error = [], "unsupported", None
    if supported(native):
        try:
            checks = _compare(model, api)
            status = "passed" if passed(checks) else "mismatch"
        except PROBE_ERRORS as exc:
            status = "probe-error"
            error = next(t.__name__ for t in PROBE_ERRORS if isinstance(exc, t))
    return {
        "native": native,
        "status": status,
        "error": error,
        "checks": checks,
        "elapsed_ns": perf_counter_ns() - start,
    }


class Scorer:
    """Load once, certify on synthetic inputs, score only new prompts, close on exit."""

    def __init__(self, path, meta):
        self.path, self.meta = path, meta
        self.model = None

    def close(self):
        if self.model is not None:
            self.model.close()
            self.model = None

    def _start(self):
        import llama_cpp as api

        ensure(api.__version__ == self.meta["runtime"], "use the frozen llama-cpp-python version")
        args = dict(
            model_path=str(self.path),
            chat_format="chatml",
            verbose=False,
            **self.meta["parameters"],
        )
        self.model = api.Llama(**args)
        probe = preflight(self.model, api)
        if probe["status"] in ("mismatch", "probe-error"):
            # Discard any state left by a failed synthetic check.
            self.close()
            self.model = api.Llama(**args)
            ensure(native_settings(self.model, api) == probe["native"], "runtime changed on reset")
        self.forward = Forward(self.model, api, probe["status"] == "passed")
        print("Synthetic check:", probe["status"], flush=True)
        return probe

    def score(self, key, system, user, expected_native=None):
        probe = self._start() if self.model is None else None
        if probe is not None and expected_native is not None:
            ensure(probe["native"] == expected_native, "runtime changed across sessions")
        start = perf_counter_ns()
        model = self.model
        tokens, options = templates.ids(model, self.meta["template"], system, user)
        ensure(all(0 <= i < model.n_vocab() for i in options), "bad token ID")
        prefill = perf_counter_ns()
        kept, fallback = self.forward.eval(tokens)
        prefill_ns = perf_counter_ns() - prefill
        logits = model._ctx.get_logits()
        values = [float(logits[i]) for i in options]
        ensure(len(values) == len(LETTERS) and all(map(isfinite, values)), "invalid choice scores")
        letter = LETTERS[values.index(max(values))]
        elapsed = perf_counter_ns() - start
        row = [key, letter, len(tokens), 1, elapsed // 1_000_000]
        receipt = {
            "key": key,
            "probe": probe,
            "reused": kept,
            "fallback": fallback,
            "blocks": [digest(tokens[i - BLOCK : i]) for i in range(BLOCK, len(tokens) + 1, BLOCK)],
            "prefill_ns": prefill_ns,
            "elapsed_ns": elapsed,
        }
        return row, receipt
