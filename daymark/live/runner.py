"""Live execution and independent deterministic replay of the recorded tool calls."""

from __future__ import annotations

import json
from collections import Counter
from contextlib import ExitStack
from importlib import import_module
from pathlib import Path

from . import VERSION
from .catalog import BUDGET, WORLDS, digest, ensure, expected_action, pair
from .environment import Environment, reference_actions
from .metrics import summarize

VIEWS = ("full", "no-history", "reset", "swapped")


class Quiet:
    def act(self, obs):
        return {"op": "done"}


class Monitor:
    """A read-only control. Checks the feed on autonomous ticks, never intervenes."""

    def act(self, obs):
        if obs.get("message") == "":
            return {"op": "list", "namespace": "feed"}
        return {"op": "done"}


def factory(spec):
    if spec in ("quiet", "monitor"):
        return Quiet if spec == "quiet" else Monitor
    if spec == "model":
        from .model import create

        return create
    module, sep, name = spec.partition(":")
    ensure(
        sep and name.isidentifier() and all(s.isidentifier() for s in module.split(".")),
        "use quiet, monitor, model or package.module:create",
    )
    return getattr(import_module(module), name)


def cases(worlds, seeds):
    ensure(
        isinstance(worlds, list)
        and worlds
        and set(worlds) <= set(WORLDS)
        and len(set(worlds)) == len(worlds),
        "expected unique world names",
    )
    ensure(
        isinstance(seeds, list)
        and seeds
        and all(type(s) is int and s >= 0 for s in seeds)
        and len(set(seeds)) == len(seeds),
        "expected unique non-negative integer seeds",
    )
    return {(w, s): pair(w, s) for w in worlds for s in seeds}


def _fingerprint(pairs):
    return digest([[w, s, stories] for (w, s), stories in pairs.items()])


def _trace(commands):
    ensure(type(commands) is list and 1 <= len(commands) <= BUDGET, "bad trace length")
    remaining = iter(commands)

    def act(obs):
        action = next(remaining, None)
        ensure(isinstance(action, dict), "incomplete or malformed action trace")
        return action

    return act


def _create(stack, create):
    actor = create()
    close = getattr(actor, "close", None)
    if close is not None:
        stack.callback(close)
    return actor


def _metadata(values):
    ensure(
        isinstance(values, dict)
        and all(isinstance(k, str) and isinstance(v, str) for k, v in values.items()),
        "metadata must contain only strings",
    )
    return values.copy()


def _usage(values):
    ensure(
        isinstance(values, dict)
        and all(isinstance(k, str) and type(v) is int and v >= 0 for k, v in values.items()),
        "usage must contain nonnegative counts",
    )
    return values


def timeline(stories, w, seed, profile, view, create=None, replay=None, check=False):
    """Execute one profile. Playback never imports or invokes the report's agent."""
    with ExitStack() as stack:
        return _timeline(stack, stories, w, seed, profile, view, create, replay, check)


def _timeline(stack, stories, w, seed, profile, view, create, replay, check):
    story = stories[profile]
    env = Environment(story, BUDGET)
    actor = None
    if replay is not None:
        ensure(len(replay) == len(story["steps"]), "incomplete timeline")
    rows, usage, metadata = [], Counter(), {}
    for idx, step in enumerate(story["steps"]):
        if check:
            act = _trace(reference_actions(step))
        elif replay is not None:
            act = _trace(replay[idx]["actions"])
        else:
            if actor is None or view == "reset":
                stack.close()
                actor = _create(stack, create)
                details = _metadata(getattr(actor, "metadata", {}))
                if idx and details != metadata:
                    raise ValueError("policy changed while running")
                metadata = details
            act = actor.act
        history = None
        if view != "no-history" and (not idx or view == "reset"):
            history = stories[1 - profile if view == "swapped" else profile]["history"]
        outcome = env.window(story, step, act, history)
        contrast = expected_action(step) != expected_action(stories[1 - profile]["steps"][idx])
        row = {"world": w, "seed": seed, "profile": profile, "contrast": contrast, **outcome}
        if check:
            ensure(
                row["passed"] and row["state_ok"],
                f"unreachable reference: {w}/{seed}/{profile}/{step['day']}",
            )
        if replay is not None:
            ensure(
                digest(row) == digest(replay[idx]),
                f"trace mismatch: {w}/{seed}/{profile}/{step['day']}",
            )
        rows.append(row)
        if actor is not None and (view == "reset" or idx == len(story["steps"]) - 1):
            usage.update(_usage(getattr(actor, "usage", {})))
    return {"rows": rows, "usage": dict(usage), "metadata": metadata}


def _histories(pairs):
    return {
        f"{w}/{seed}/{i}": s["history"] for (w, seed), p in pairs.items() for i, s in enumerate(p)
    }


def read_json(path):
    def unique(pairs):
        result = dict(pairs)
        ensure(len(result) == len(pairs), "duplicate JSON key")
        return result

    def reject(token):
        raise ValueError(f"invalid JSON number {token}")

    return json.loads(
        Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique, parse_constant=reject
    )


def write_new(path, payload):
    content = json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    write_text(path, content)


def write_text(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(content)


def run(worlds, seeds, agent="quiet", view="full", *, progress=None, cache=None, create=None):
    ensure(view in VIEWS, "unknown history condition")
    pairs = cases(worlds, seeds)
    if create is None:
        create = factory(agent)
    run_info = {
        "version": VERSION,
        "digest": _fingerprint(pairs),
        "worlds": worlds,
        "seeds": seeds,
        "agent": agent,
        "view": view,
        "budget": BUDGET,
    }
    rows, usage, metadata = [], Counter(), None
    for (w, seed), stories in pairs.items():
        for profile in range(2):
            path = None
            if cache:
                with ExitStack() as stack:
                    config = _metadata(getattr(_create(stack, create), "metadata", {}))
                path = Path(cache) / f"{digest([run_info, config])}-{w}-{seed}-{profile}.json"
            if path and path.is_file():
                result = read_json(path)
                timeline(stories, w, seed, profile, view, replay=result["rows"])
                ensure(result["metadata"] == config, "incompatible cached settings")
            else:
                result = timeline(stories, w, seed, profile, view, create=create)
                if path:
                    ensure(result["metadata"] == config, "policy metadata changed")
                    write_new(path, result)
            if metadata is not None:
                ensure(metadata == result["metadata"], "policy metadata changed")
            metadata = result["metadata"]
            rows.extend(result["rows"])
            usage.update(_usage(result["usage"]))
            if progress:
                progress(w, seed, profile, result)
    return {
        **run_info,
        "metadata": metadata,
        "usage": dict(usage),
        "histories": _histories(pairs),
        "metrics": summarize(rows),
        "rows": rows,
    }


def verify(report):
    """Rebuild worlds, replay exactly, reject missing, reordered or tampered steps."""
    ensure(
        report["version"] == VERSION
        and type(report["budget"]) is int
        and report["budget"] == BUDGET,
        "protocol mismatch",
    )
    ensure(
        isinstance(report["agent"], str) and report["agent"].isprintable() and report["agent"],
        "invalid agent name",
    )
    _metadata(report["metadata"])
    _usage(report["usage"])
    ensure(report["view"] in VIEWS, "unknown view")
    pairs = cases(report["worlds"], report["seeds"])
    ensure(_fingerprint(pairs) == report["digest"], "dataset fingerprint mismatch")
    ensure(report["histories"] == _histories(pairs), "history mismatch")
    rows = report["rows"]
    ensure(len(rows) == len(pairs) * 32, "incorrect row count")
    start = 0
    for (w, seed), stories in pairs.items():
        for i in range(2):
            timeline(stories, w, seed, i, report["view"], replay=rows[start : start + 16])
            start += 16
    ensure(digest(summarize(rows)) == digest(report["metrics"]), "metrics mismatch")
    return report
