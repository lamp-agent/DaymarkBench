"""Run each history in a fresh session and reconstruct all grades from decisions."""

from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from importlib import import_module
from pathlib import Path

from ..live.catalog import digest, ensure
from ..live.runner import _create, _metadata, _usage, read_json, write_new
from . import VERSION
from .catalog import MODES, prepare
from .metrics import summarize


class First:
    def act(self, observation):
        return {"choice": observation["options"][0]["id"], "mode": "confirm"}


def factory(spec):
    if spec == "first":
        return First
    if spec == "model":
        from .model import create

        return create
    if spec in ("learned", "options-only"):
        from . import baselines

        return baselines.learned if spec == "learned" else baselines.options_only
    module, sep, name = spec.partition(":")
    ensure(
        sep and name.isidentifier() and all(s.isidentifier() for s in module.split(".")),
        "use first, learned, options-only, model or package.module:create",
    )
    return getattr(import_module(module), name)


def clean(raw, observation):
    """Count invalid predictions as misses and discard extraneous text."""
    if type(raw) is dict and set(raw) == {"choice", "mode"}:
        labels = [o["id"] for o in observation["options"]]
        if raw["mode"] in MODES and raw["choice"] in labels:
            return raw.copy()
    return {"invalid": True}


def _report(worlds, seeds, view, agent, answers, metadata, usage, rows, fingerprint):
    ensure(isinstance(agent, str) and agent and agent.isprintable(), "invalid agent ID")
    ensure(
        isinstance(answers, list) and len(answers) == len(rows),
        "expected exactly one answer per case",
    )
    for row, raw in zip(rows, answers, strict=True):
        answer = clean(raw, row["observation"])
        row.update(answer=answer, passed=answer == row["expected"])
    return {
        "version": VERSION,
        "digest": fingerprint,
        "worlds": worlds,
        "seeds": seeds,
        "agent": agent,
        "view": view,
        "metadata": _metadata(metadata),
        "usage": dict(_usage(usage)),
        "rows": rows,
        "metrics": summarize(rows),
    }


def from_answers(worlds, seeds, view, agent, answers, metadata=None, usage=None):
    """Grade in canonical dataset order. Use the blind import tool for scrambled rows."""
    rows, fingerprint = prepare(worlds, seeds, view)
    if agent in ("learned", "options-only"):
        ensure(not any(10000 <= s < 10032 for s in seeds), "overlap with supervised training seeds")
    return _report(
        worlds,
        seeds,
        view,
        agent,
        answers,
        {} if metadata is None else metadata,
        {} if usage is None else usage,
        rows,
        fingerprint,
    )


def verify(report):
    ensure(report["version"] == VERSION, "unsupported Forks version")
    rebuilt = from_answers(
        report["worlds"],
        report["seeds"],
        report["view"],
        report["agent"],
        [row["answer"] for row in report["rows"]],
        report["metadata"],
        report["usage"],
    )
    ensure(digest(rebuilt) == digest(report), "Forks report mismatch")
    return rebuilt


def _predict(create, obs, metadata):
    with ExitStack() as stack:
        policy = _create(stack, create)
        ensure(_metadata(getattr(policy, "metadata", {})) == metadata, "changing policy metadata")
        decision = clean(policy.act(deepcopy(obs)), obs)
        counts = _usage(getattr(policy, "usage", {}))
        return {"answer": decision, "usage": dict(counts)}


def run(worlds, seeds, agent="first", view="full", *, create=None, cache=None, progress=None):
    rows, fingerprint = prepare(worlds, seeds, view)
    if create is None:
        create = factory(agent)
    with ExitStack() as stack:
        metadata = _metadata(getattr(_create(stack, create), "metadata", {}))
    if agent in ("learned", "options-only"):
        ensure(not any(10000 <= s < 10032 for s in seeds), "overlap with supervised training seeds")
    counts = Counter()
    answers = []
    for row in rows:
        obs = row["observation"]
        # Bind to the cell, not only rendered text. Redaction can give two different
        # users the same input. They must still get independent model requests.
        key = digest([VERSION, agent, metadata, view, row["world"], row["seed"], row["bits"], obs])
        path = Path(cache) / (key + ".json") if cache else None
        if path and path.is_file():
            item = read_json(path)
            ensure(
                item["key"] == key and item["answer"] == clean(item["answer"], obs),
                "bad checkpoint",
            )
            ensure(
                digest([key, item["answer"], item["usage"]]) == item["checksum"],
                "checkpoint corrupted",
            )
        else:
            item = _predict(create, obs, metadata)
            if path:
                write_new(
                    path,
                    {**item, "key": key, "checksum": digest([key, item["answer"], item["usage"]])},
                )
        counts.update(_usage(item["usage"]))
        answers.append(item["answer"])
        if progress and len(answers) % 8 == 0:
            progress(row["world"], row["seed"], len(answers), len(rows))
    return _report(worlds, seeds, view, agent, answers, metadata, dict(counts), rows, fingerprint)
