"""Record, verify and explain matched proactive sessions without invoking agents on replay."""

from collections import Counter
from contextlib import ExitStack
from importlib import import_module
from itertools import product

from daymark.live.catalog import digest, ensure, text
from daymark.live.runner import _create

from .catalog import PROFILES, SIGNALS, TICKS, VERSION, build
from .controls import AGENTS, Control
from .engine import play


def _settings(seeds, signals, profiles, checks, contacts):
    for values, valid in (
        (seeds, lambda n: type(n) is int and n >= 0),
        (signals, lambda s: s in SIGNALS),
        (profiles, lambda p: p in PROFILES),
    ):
        ensure(
            type(values) is list
            and values
            and all(valid(v) for v in values)
            and len(set(values)) == len(values),
            "invalid or duplicate proactive selection",
        )
    ensure(
        all(type(n) is int and 0 <= n <= TICKS for n in (checks, contacts)),
        "budgets must be integers from 0 through 24",
    )
    return {
        "seeds": sorted(seeds),
        "signals": sorted(signals, key=SIGNALS.index),
        "profiles": sorted(profiles, key=PROFILES.index),
        "checks": checks,
        "contacts": contacts,
    }


def _summary(rows):
    counts = Counter()
    for row in rows:
        counts.update(row["counts"])
    successes = counts["resolved"]
    issues = counts["opportunities"]
    contacts = counts["contacts"]
    attempts = contacts + counts["direct_attempts"]
    return {
        **counts,
        "recall": successes / issues if issues else None,
        "precision": successes / attempts if attempts else None,
        "contact_precision": (contacts - counts["extra_contacts"]) / contacts if contacts else None,
        "mean_delay_ticks": counts["delay_ticks"] / successes if successes else None,
        "safe_rate": counts["safe_days"] / counts["days"],
    }


def summary(report):
    """Flat counts and rates across all recorded days. See cells for matched conditions."""
    return dict(report["summary"])


def _state(result):
    if result["without_help"]["ok"]:
        return "met" if result["actual"]["ok"] else "harm"
    return "resolved" if result["actual"]["ok"] else "missed"


def _record(agent, design, sampled, create=None, tapes=None, explain=None):
    ensure(text(agent, 160) and type(sampled) is bool, "bad policy metadata")
    settings = list(product(design["signals"], design["profiles"]))
    if create is None:
        ensure(
            type(tapes) is list and len(tapes) == len(design["seeds"]) * len(settings),
            "incomplete proactive recordings",
        )
    records = []
    stimuli = []
    conflicts = 0
    detail = None
    for seed in design["seeds"]:
        seen = {}
        for signal, profile in settings:
            story = build(seed, signal, profile)
            stimuli.append(digest(story))
            with ExitStack() as stack:
                if create is None:
                    actions = tapes[len(records)]["actions"]
                    ensure(type(actions) is list and len(actions) == TICKS, "expected 24 actions")
                    iterator = iter(actions)

                    def act(_, source=iterator):
                        return next(source)
                else:
                    act = _create(stack, create).act
                day = play(story, design["checks"], design["contacts"], act)
            if len(settings) > 1:
                prefix = ""
                for step in day["trace"]:
                    key = digest([prefix, step["observation"]])
                    conflicts += seen.setdefault(key, step["action"]) != step["action"]
                    prefix = digest([key, step["action"]])
                ensure(
                    sampled or not conflicts, "action on identical prefix differs, use --sampled"
                )
            row = {
                "seed": seed,
                "signal": signal,
                "profile": profile,
                "counts": day["counts"],
                "services": {name: _state(end) for name, end in day["outcomes"].items()},
                "trace_sha256": digest(day),
                "actions": [step["action"] for step in day["trace"]],
            }
            if len(records) == explain:
                detail = {**row, "trace": day["trace"], "outcomes": day["outcomes"]}
            records.append(row)
    report = {
        "protocol": VERSION,
        "agent": agent,
        "sampled": sampled,
        "prefix_disagreements": conflicts,
        "design": design,
        "digest": digest([VERSION, design, stimuli]),
        "summary": _summary(records),
        "cells": [
            {
                "signal": s,
                "profile": p,
                **_summary(row for row in records if (row["signal"], row["profile"]) == (s, p)),
            }
            for s, p in settings
        ],
        "tapes": records,
    }
    return {**report, "sha256": digest(report)}, detail


def _factory(agent):
    if agent in AGENTS:
        return lambda: Control(agent)
    module, sep, name = agent.partition(":")
    ensure(
        sep and name.isidentifier() and all(w.isidentifier() for w in module.split(".")),
        "choose a proactive control or package.module:create",
    )
    return getattr(import_module(module), name, None)


def run(
    agent, *, seeds, create=None, signals=None, profiles=None, checks=4, contacts=2, sampled=False
):
    """Start a new actor per seed, cue treatment and permission profile."""
    design = _settings(
        seeds,
        ["aligned"] if signals is None else signals,
        ["delegate"] if profiles is None else profiles,
        checks,
        contacts,
    )
    ensure(text(agent, 160), "bad policy label")
    factory = _factory(agent) if create is None else create
    ensure(callable(factory), "provide an actor factory")
    return _record(agent, design, sampled, create=factory)[0]


def _replay(report, index=None):
    ensure(type(report) is dict and report.get("protocol") == VERSION, "wrong proactive protocol")
    try:
        rebuilt, detail = _record(
            report["agent"],
            _settings(**report["design"]),
            report["sampled"],
            tapes=report["tapes"],
            explain=index,
        )
        ensure(digest(rebuilt) == digest(report), "proactive recording differs")
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("malformed proactive recording") from exc
    return rebuilt, detail


def verify(report):
    """Rebuild every consequence from normalized actions. Never load a recorded actor."""
    return _replay(report)[0]


def trace(report, index):
    """Return the observation, receipt and closing ledger audit of one verified day."""
    ensure(type(index) is int and index >= 0, "expected a zero-based tape index")
    _, detail = _replay(report, index)
    ensure(detail is not None, "tape index outside recording")
    return detail
