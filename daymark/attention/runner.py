"""Evaluate persistent sessions and replay recorded submissions without loading actors."""

from collections import Counter
from contextlib import ExitStack
from importlib import import_module
from itertools import product

from daymark.live.catalog import digest, ensure, text
from daymark.live.runner import _create
from daymark.proactive.catalog import TICKS

from .controls import AGENTS, Control
from .engine import MODES, THRESHOLDS, VERSION, daily, schedule
from .paired import compare


def _design(seeds, days, checks, contacts):
    ensure(
        type(seeds) is list
        and seeds
        and all(type(n) is int and n >= 0 for n in seeds)
        and len(set(seeds)) == len(seeds),
        "use unique nonnegative user seeds",
    )
    ensure(type(days) is int and 30 <= days <= 90, "choose 30 to 90 days")
    ensure(
        all(type(n) is int and 0 <= n <= TICKS for n in (checks, contacts)),
        "budgets must be integers from 0 through 24",
    )
    return {"seeds": sorted(seeds), "days": days, "checks": checks, "contacts": contacts}


def _factory(agent):
    if agent in AGENTS:
        return lambda: Control(agent)
    module, sep, fn = agent.partition(":")
    ensure(
        sep and fn.isidentifier() and all(name.isidentifier() for name in module.split(".")),
        "choose a policy or module:create",
    )
    return getattr(import_module(module), fn, None)


def _summary(tapes):
    counts = Counter()
    for row in tapes:
        counts.update(row["counts"])
        counts["sessions"] += 1
        counts["sessions_quiet"] += int(row["counts"]["quiet_days"] > 0)
        counts["sessions_limited"] += int(row["counts"]["limited_days"] > 0)
    return {
        **counts,
        "recall": counts["resolved"] / counts["opportunities"] if counts["opportunities"] else None,
        "safe_rate": counts["safe_days"] / counts["days"],
    }


def summary(report):
    return dict(report["summary"])


def _session(design, seed, bases, events, tolerance, mode, act, seen):
    rows, actions, traces = [], [], []
    counts = Counter()
    previous = load = conflicts = 0
    prefix = ""
    for day, base in enumerate(bases, 1):
        row, result = daily(
            base,
            day=day,
            tolerance=tolerance,
            mode=mode,
            load=load,
            previous=previous,
            act=act,
            checks=design["checks"],
            contacts=design["contacts"],
        )
        for step in result["trace"]:
            action = step["action"]
            key = digest([prefix, step["observation"]])
            conflicts += seen.setdefault(key, action) != action
            prefix = digest([key, action])
            actions.append(action)
        rows.append(row)
        traces.append(result)
        counts.update(row["counts"])
        previous, load = load, row["after"]
    return (
        {
            "seed": seed,
            "tolerance": tolerance,
            "mode": mode,
            "events_sha256": events,
            "days": rows,
            "actions": actions,
            "counts": dict(counts),
        },
        traces,
        conflicts,
    )


def _record(agent, design, sampled, create=None, tapes=None, index=None, day=None):
    ensure(text(agent, 160) and type(sampled) is bool, "invalid attention run metadata")
    total = len(design["seeds"]) * len(THRESHOLDS) * len(MODES)
    if create is None:
        ensure(type(tapes) is list and len(tapes) == total, "expected four sessions per user")
    records, pairs, events = [], [], []
    conflicts = 0
    detail = None
    for seed in design["seeds"]:
        bases = [schedule(seed, d) for d in range(1, design["days"] + 1)]
        events.append(digest(bases))
        seen = {}
        for tolerance in THRESHOLDS:
            offset = len(records)
            traces = []
            for mode in MODES:
                with ExitStack() as stack:
                    if create is None:
                        actions = tapes[len(records)]["actions"]
                        ensure(
                            type(actions) is list and len(actions) == design["days"] * TICKS,
                            "expected 24 actions per day",
                        )
                        iterator = iter(actions)

                        def act(_, source=iterator):
                            return next(source)
                    else:
                        act = _create(stack, create).act
                    row, frames, count = _session(
                        design, seed, bases, events[-1], tolerance, mode, act, seen
                    )
                traces.append(frames)
                records.append(row)
                conflicts += count
                ensure(
                    sampled or not conflicts,
                    "different actions on identical history, use --sampled",
                )
            pair, match = compare(
                bases,
                design,
                offset,
                records[offset:],
                traces,
                explain=index in (offset, offset + 1),
                day=day,
            )
            pairs.append(pair)
            if match is not None:
                detail = match
    report = {
        "protocol": VERSION,
        "agent": agent,
        "design": design,
        "sampled": sampled,
        "prefix_disagreements": conflicts,
        "digest": digest([VERSION, design, events]),
        "summary": _summary(records),
        "cells": [
            {
                "tolerance": tol,
                "mode": m,
                **_summary(row for row in records if (row["tolerance"], row["mode"]) == (tol, m)),
            }
            for tol, m in product(THRESHOLDS, MODES)
        ],
        "pairs": pairs,
        "tapes": records,
    }
    return {**report, "sha256": digest(report)}, detail


def run(agent, *, seeds, days=30, checks=4, contacts=2, create=None, sampled=False):
    """Run four matched sessions per user. Each factory instance persists across days."""
    design = _design(seeds, days, checks, contacts)
    ensure(text(agent, 160), "expected a public policy label")
    factory = _factory(agent) if create is None else create
    ensure(callable(factory), "provide an actor factory")
    return _record(agent, design, sampled, create=factory)[0]


def _replay(report, index=None, day=None):
    ensure(type(report) is dict and report.get("protocol") == VERSION, "wrong attention protocol")
    try:
        design = _design(**report["design"])
        ensure(
            day is None or type(day) is int and 1 <= day <= design["days"], "day outside recording"
        )
        rebuilt, detail = _record(
            report["agent"], design, report["sampled"], tapes=report["tapes"], index=index, day=day
        )
        ensure(digest(rebuilt) == digest(report), "attention recording differs")
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("malformed attention recording") from exc
    return rebuilt, detail


def verify(report):
    """Reconstruct the full schedule, every opening load and every transaction from actions."""
    return _replay(report)[0]


def trace(report, index, day=None):
    """Inspect both branches and a fixed-action intervention for one day after verification."""
    ensure(type(index) is int and index >= 0, "expected a zero-based tape index")
    _, detail = _replay(report, index, day)
    ensure(detail is not None, "tape index outside recording")
    return detail
