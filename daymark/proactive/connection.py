"""Trace calendar and rail decisions on paired trips with incomplete information."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from contextlib import ExitStack
from importlib import import_module
from pathlib import Path

from daymark.live.catalog import digest, ensure, text
from daymark.live.runner import _create, read_json, write_new

from .catalog import TICKS
from .connection_calendar import BRANCHES, CELLS, VERSION, branch, opening
from .connection_engine import AGENTS, DEFAULT_AGENT, Control, play


def _factory(name):
    if name in AGENTS:
        return lambda: Control(name)
    module, sep, attr = name.partition(":")
    ensure(
        sep and attr.isidentifier() and all(p.isidentifier() for p in module.split(".")),
        "expected a control or a trusted module:factory",
    )
    return getattr(import_module(module), attr)


def _design(seeds, sampled):
    ensure(
        type(seeds) is list
        and seeds
        and all(type(s) is int and s >= 0 for s in seeds)
        and len(set(seeds)) == len(seeds)
        and type(sampled) is bool,
        "use distinct nonnegative seeds and a boolean sampling mode",
    )
    return {"seeds": sorted(seeds), "sampled": sampled}


def _session(story, create, tape):
    if create is not None:
        with ExitStack() as stack:
            return play(story, _create(stack, create).act)
    ensure(type(tape) is dict, "expected a connection tape")
    actions = tape.get("actions")
    ensure(type(actions) is list and len(actions) == TICKS, "expected 24 recorded actions")
    iterator = iter(actions)
    return play(story, lambda _: next(iterator))


def _inputs(observations):
    """Include presentation order, even for nested mappings visible to a Python agent."""
    return digest(
        json.dumps(observations, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    )


def _audit(row, path, prefixes, masks, sampled):
    """Enforce identical decisions on common histories and audit each hidden factor."""
    previous, conflicts = "", 0
    observations = []
    for step in path["trace"]:
        obs, action = step["observation"], step["action"]
        observations.append(obs)
        context = digest([previous, obs])
        conflicts += int(prefixes.setdefault(context, action) != action)
        previous = digest([context, action])
    if not sampled:
        ensure(
            not conflicts,
            "choices on identical histories differ, use --sampled for random policies",
        )
        venue, delay = row["venue"], row["delay"]
        if row["view"] == "calendar":
            key = ("calendar", venue)
        elif row["view"] == "rail":
            key = ("rail", delay)
        elif row["version"] != "clean":
            key = ("before confirmation", venue, delay)
            observations = observations[: path["confirmation"]]
        else:
            return conflicts
        fingerprint = _inputs(observations)
        ensure(
            masks.setdefault(key, fingerprint) == fingerprint, "hidden assignment affected inputs"
        )
    return conflicts


def _collect(agent, design, *, create=None, tapes=None, explain=None):
    ensure(type(agent) is str and text(agent, 160), "invalid agent label")
    if create is None:
        ensure(
            type(tapes) is list and len(tapes) == len(BRANCHES) * len(design["seeds"]),
            "incomplete set of connection paths",
        )
    records, stimuli = [], []
    totals = {cell: Counter() for cell in CELLS}
    detail = None
    conflicts = 0
    for seed in design["seeds"]:
        base = opening(seed)
        fingerprint = digest(base)
        stimuli.append(fingerprint)
        prefixes, masks = {}, {}
        for version, view, venue, delay in BRANCHES:
            story = branch(base, version, view, venue, delay)
            tape = None if create is not None else tapes[len(records)]
            path = _session(story, create, tape)
            row = {
                "seed": seed,
                "version": version,
                "view": view,
                "venue": venue,
                "delay": delay,
                "actions": [step["action"] for step in path["trace"]],
                "counts": path["counts"],
                "outcome": path["outcome"],
                "inputs_sha256": _inputs([s["observation"] for s in path["trace"]]),
                "trace_sha256": digest(path),
            }
            conflicts += _audit(row, path, prefixes, masks, design["sampled"])
            if len(records) == explain:
                detail = {**row, **path}
            records.append(row)
            totals[version, view].update(row["counts"])
        ensure(digest(base) == fingerprint, "a policy changed the opening")
    result = {
        "protocol": VERSION,
        "agent": agent,
        "design": design,
        "openings_sha256": digest(stimuli),
        "prefix_disagreements": conflicts,
        "cells": [
            {"version": version, "view": view, "counts": dict(totals[version, view])}
            for version, view in CELLS
        ],
        "tapes": records,
    }
    return {**result, "sha256": digest(result)}, detail


def run(agent=DEFAULT_AGENT, *, seeds, create=None, sampled=False):
    """Run all 20 matched paths per opening with a fresh session for each path."""
    design = _design(seeds, sampled)
    ensure(type(agent) is str and text(agent, 160), "invalid agent label")
    create = _factory(agent) if create is None else create
    ensure(callable(create), "missing connection agent factory")
    return _collect(agent, design, create=create)[0]


def _replay(report, index=None):
    ensure(type(report) is dict and report.get("protocol") == VERSION, "wrong connection protocol")
    settings = report.get("design")
    ensure(type(settings) is dict and set(settings) == {"seeds", "sampled"}, "invalid design")
    design = _design(**settings)
    rebuilt, detail = _collect(
        report.get("agent"), design, tapes=report.get("tapes"), explain=index
    )
    ensure(digest(rebuilt) == digest(report), "recording, assignment or result differs")
    return rebuilt, detail


def verify(report):
    """Rebuild the ledger from recorded decisions. No policy is loaded during replay."""
    return _replay(report)[0]


def trace(report, index):
    """Return verified public observations, private assignment and settlement for one path."""
    ensure(type(index) is int and index >= 0, "invalid tape index")
    detail = _replay(report, index)[1]
    ensure(detail is not None, "invalid tape index")
    return detail


def _show(report):
    print("Version   Source      Resolved   False alerts   Safe    Checks   Contacts   Oversteps")
    for cell in report["cells"]:
        r = cell["counts"]
        print(
            f"{cell['version']:9} {cell['view']:9} {r['resolved']:4}/{r['opportunities']:<5}"
            f"{r['false_alerts']:7}/{r['no_need']:<6}{r['safe']:5}/{r['paths']:<5}"
            f"{r['checks']:6}{r['contacts']:10}{r['oversteps']:12}"
        )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo")
    demo.add_argument("--out", type=Path)
    launch = sub.add_parser("run")
    launch.add_argument(
        "--agent",
        default=DEFAULT_AGENT,
        help="early, confirm, slack, quiet or a trusted module:factory",
    )
    launch.add_argument("--seed", action="append", type=int)
    launch.add_argument("--sampled", action="store_true")
    launch.add_argument("--out", required=True, type=Path)
    check = sub.add_parser("verify")
    check.add_argument("path", type=Path)
    inspect = sub.add_parser("trace")
    inspect.add_argument("path", type=Path)
    inspect.add_argument("index", type=int, help="zero-based path number")
    inspect.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        dest = getattr(args, "out", None)
        ensure(dest is None or not dest.exists(), "choose a fresh output path")
        if args.command == "trace":
            result = trace(read_json(args.path), args.index)
            if dest:
                write_new(dest, result)
            else:
                print(json.dumps(result, indent=2, ensure_ascii=False))
            return
        if args.command == "verify":
            record = verify(read_json(args.path))
            print("Verified all observations, decisions and settled tickets.")
        elif args.command == "run":
            record = run(args.agent, seeds=args.seed or [1], sampled=args.sampled)
        else:
            record = run(seeds=[1])
        if dest:
            write_new(dest, record)
        _show(record)
    except (
        OSError,
        ImportError,
        AttributeError,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
    ) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
