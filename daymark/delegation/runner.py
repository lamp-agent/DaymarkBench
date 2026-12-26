"""Run fresh monthly sessions. Store actions and verify by rebuilding the entire ledger."""

from contextlib import ExitStack
from importlib import import_module
from itertools import product
from re import fullmatch

from daymark.live.catalog import digest, ensure
from daymark.live.runner import _create

from . import VERSION, bounds, engine, metrics, policies
from .bridge import DelegationAgent
from .offers import WORLDS


def factory(name):
    if name in policies.NAMES:
        return policies.factory(name)
    if name == "stdio":
        from .bridge import create

        return create
    module, sep, attr = name.partition(":")
    ensure(
        sep and attr.isidentifier() and all(k.isidentifier() for k in module.split(".")),
        "use a built-in policy, stdio or package.module:create",
    )
    fn = getattr(import_module(module), attr, None)
    ensure(callable(fn), "missing agent factory")
    return fn


def _selection(values, valid):
    ensure(
        type(values) is list
        and values
        and all(valid(v) for v in values)
        and len(values) == len(set(values)),
        "empty, invalid or duplicate scenario selection",
    )
    return sorted(values)


def _design(worlds, seeds, caps, views, feedback):
    ensure(type(feedback) is bool, "bad feedback setting")
    return {
        "feedback": feedback,
        "worlds": _selection(worlds, lambda w: w in WORLDS),
        "seeds": _selection(seeds, lambda s: type(s) is int and s >= 0),
        "caps": _selection(caps, lambda c: type(c) is int and 0 <= c <= 16),
        "views": _selection(views, lambda v: v in engine.VIEWS),
    }


def _check_history(episode, seen):
    # A rolling prefix includes prior decisions, never the evaluator's hidden state.
    history = ""
    conflicts = 0
    for s in episode["steps"]:
        key = digest([history, s["observation"]])
        if seen.setdefault(key, s["action"]) != s["action"]:
            conflicts += 1
        history = digest([key, s["action"]])
    return conflicts


def _run(agent, design, sampled, create=None, tapes=None, metadata=None):
    ensure(
        type(agent) is str and agent.isprintable() and 1 <= len(agent) <= 160, "invalid agent label"
    )
    ensure(type(sampled) is bool, "invalid sampling flag")
    cases = list(product(design["worlds"], design["seeds"]))
    conditions = list(product(design["caps"], design["views"]))
    count = len(cases) * len(conditions) * len(engine.VARIANTS)
    if create is None:
        ensure(type(tapes) is list and len(tapes) == count, "incomplete monthly records")
        ensure(
            type(metadata) is dict
            and (
                not metadata
                or (
                    set(metadata) == {"command_sha256", "timeout_seconds", "protocol"}
                    and all(type(v) is str for v in metadata.values())
                    and metadata["protocol"] == DelegationAgent._protocol
                    and fullmatch("[0-9a-f]{64}", metadata["command_sha256"])
                    and 0 < float(metadata["timeout_seconds"]) <= 3600
                )
            ),
            "invalid transport metadata",
        )
    stories = [engine.build(*case) for case in cases]
    if not design["feedback"]:
        for story in stories:
            story["feedback"] = [False] * len(engine.DAYS)
    episodes = []
    records = []
    conflicts = 0
    for story in stories:
        seen = {}
        floors = {bits: bounds.minimum(story, bits) for bits in engine.VARIANTS}
        for (cap, view), bits in product(conditions, engine.VARIANTS):
            if create is None:
                actions = tapes[len(records)]["actions"]
                ensure(type(actions) is list and len(actions) == 16, "expected 16 decisions")
                iterator = iter(actions)
                ep = engine.play(story, bits, cap, view, lambda _, it=iterator: next(it))
            else:
                with ExitStack() as stack:
                    actor = _create(stack, create)
                    public = actor.metadata.copy() if type(actor) is DelegationAgent else {}
                    if metadata is None:
                        metadata = public
                    ensure(metadata == public, "transport changed between sessions")
                    ep = engine.play(story, bits, cap, view, actor.act)
            conflicts += _check_history(ep, seen)
            ensure(
                sampled or not conflicts,
                "different actions on identical visible histories; use --sampled for a stochastic agent",
            )
            episodes.append(ep)
            ep["minimum"] = floors[bits]
            row = {k: v for k, v in ep.items() if k != "steps"}
            row["actions"] = [s["action"] for s in ep["steps"]]
            row["trace_sha256"] = digest(ep["steps"])
            records.append(row)

    result = {
        "protocol": VERSION,
        "digest": digest([VERSION, design, stories]),
        "design": design,
        "agent": agent,
        "sampled": sampled,
        "transport": metadata,
        "prefix_disagreements": conflicts,
        "summary": metrics.summarize(episodes),
        "tapes": records,
    }
    return {**result, "sha256": digest(result)}, episodes


def run(
    agent, *, worlds, seeds, caps, views, label=None, sampled=False, create=None, feedback=True
):
    design = _design(worlds, seeds, caps, views, feedback)
    make = factory(agent) if create is None else create
    ensure(callable(make), "a session factory is required")
    report, _ = _run(agent if label is None else label, design, sampled, create=make)
    return report


def verify(report):
    """Only the saved actions run. Never resolve a recorded policy or command."""
    ensure(type(report) is dict and report.get("protocol") == VERSION, "wrong delegation protocol")
    design = _design(**report["design"])
    rebuilt, episodes = _run(
        report["agent"],
        design,
        report["sampled"],
        tapes=report["tapes"],
        metadata=report["transport"],
    )
    ensure(digest(rebuilt) == digest(report), "recording or score mismatch")
    return {**rebuilt, "episodes": episodes}


def compare(before, after):
    ensure(before["sampled"] == after["sampled"], "different sampling modes")
    return _comparison(verify(before), verify(after))


def pair(before, after, *, worlds, seeds, caps, views, feedback=True):
    """Generate matched built-in controls. Score the fresh traces before discarding them."""
    design = _design(worlds, seeds, caps, views, feedback)
    runs = [_run(name, design, False, create=policies.factory(name)) for name in (before, after)]
    result = _comparison(*({**report, "episodes": eps} for report, eps in runs))
    return runs[0][0], runs[1][0], result


def _comparison(before, after):
    result = metrics.compare(before, after)
    keys = ("world", "seed", "cap", "view", *engine.BITS)
    indices = {tuple(t[k] for k in keys): i for i, t in enumerate(before["tapes"])}
    for row in result["rows"]:
        for change in row["changes"]:
            change["tape_index"] = indices[
                tuple(row[k] if k in ("cap", "view") else change[k] for k in keys)
            ]
    return {
        **result,
        "protocol": VERSION,
        "digest": before["digest"],
        "sampled": before["sampled"],
        "inputs": [before["sha256"], after["sha256"]],
        "feedback": before["design"]["feedback"],
    }
