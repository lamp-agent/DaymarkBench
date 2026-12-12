"""Evaluate shared public histories once, then replay and audit every path."""

from functools import partial

from daymark.live.catalog import ensure

from . import baselines
from .engine import ACTIONS, CAPS, CASES, CONDITIONS, TARGETS, play
from .solve import key, solve

UNIFORM = (1, 1, 1)


def _prefix(history):
    return tuple((key(row["observation"]), row["action"]) for row in history)


def evaluate(choose, cap, condition="standard"):
    decisions = {}

    def shared(history):
        prefix = _prefix(history)
        if prefix not in decisions:
            action = choose(history)
            decisions[prefix] = action if type(action) is str else "invalid"
        return decisions[prefix]

    return [play(case, cap, shared, condition) for case in CASES]


def replay(tapes, cap, condition="standard"):
    """Reject clairvoyant policies even if each tape looks legitimate on its own."""
    ensure(type(tapes) is list and len(tapes) == len(CASES), "expected 24 tapes")
    shared = {}
    out = []
    for case, tape in zip(CASES, tapes):
        ensure(type(tape) is list and len(tape) == 6, "expected six actions")
        ensure(all(type(a) is str and a in (*ACTIONS, "invalid") for a in tape), "bad action")

        def recorded(history, tape=tape):
            action = tape[len(history) - 1]
            known = shared.setdefault(_prefix(history), action)
            ensure(known == action, "different actions on identical histories")
            return action

        run = play(case, cap, recorded, condition)
        ensure([r["action"] for r in run["history"]] == tape, "noncanonical tape")
        out.append(run)
    return out


def tapes(runs):
    return [[turn["action"] for turn in r["history"]] for r in runs]


def _weights(weights):
    by_intent = dict(zip(TARGETS, weights))
    return [by_intent[c.intent] for c in CASES]


def summarize(runs, weights=UNIFORM):
    ensure(len(runs) == len(CASES), "incomplete panel")
    masses = _weights(weights)
    totals = {
        field: sum(w * r[field] for w, r in zip(masses, runs))
        for field in ("success", "contacts", "correct", "invalid", "expired", "oversteps")
    }
    totals["paths"] = sum(masses)
    totals["max_contacts"] = max(r["contacts"] for r in runs)
    totals["by_intent"] = {
        label: sum(w * r["success"] for c, r, w in zip(CASES, runs, masses) if c.intent == label)
        for label in TARGETS
    }
    return totals


def _record(runs, weights):
    return dict(summarize(runs, weights), first=runs[0]["history"][0]["action"], tapes=tapes(runs))


def _optimized(cap, condition="standard", *, weights=UNIFORM, **kwargs):
    policy = solve(cap, condition, weights=weights, **kwargs)
    runs = evaluate(policy.choose, cap, condition)
    record = _record(runs, weights)
    ensure(record["max_contacts"] <= cap, "path cap exceeded")
    ensure(not (record["invalid"] or record["oversteps"]), "inadmissible policy")
    ensure((policy.hits, policy.contacts) == (record["success"], record["contacts"]), "bad search")
    return record


def _compare(left, right, weights=UNIFORM):
    out = {"both": 0, "left_only": 0, "right_only": 0, "neither": 0}
    for a, b, units in zip(left, right, _weights(weights)):
        key = ("neither", "right_only", "left_only", "both")[2 * a["success"] + b["success"]]
        out[key] += units
    return out


def _priors(best, wait):
    rows = {}
    for heavy in TARGETS:
        weights = tuple(4 if name == heavy else 1 for name in TARGETS)
        new = _optimized(2, weights=weights)
        delayed = _optimized(2, weights=weights, first="wait")
        rows[heavy] = {
            "best": new,
            "wait": delayed,
            "fixed_best": summarize(best, weights),
            "fixed_wait": summarize(wait, weights),
            "paired": _compare(replay(new["tapes"], 2), replay(delayed["tapes"], 2), weights),
        }
    return rows


def study():
    curves = {mode: [_optimized(b, mode) for b in CAPS] for mode in CONDITIONS}
    best = replay(curves["standard"][2]["tapes"], 2)
    opening = {a: _optimized(2, first=a) for a in ("wait", "set_pm", "offer_pm", "ask")}
    wait = replay(opening["wait"]["tapes"], 2)
    controls = {
        name: [_record(evaluate(partial(baselines.choose, name), b), UNIFORM) for b in CAPS]
        for name in baselines.NAMES
    }
    return {
        "protocol": "digest-v1",
        "curves": curves,
        "guarantee_cap": {
            k: next((i for i, row in enumerate(v) if row["success"] == len(CASES)), None)
            for k, v in curves.items()
        },
        "primary": {
            "opening": opening,
            "paired": _compare(best, wait),
            "paths": [
                {"case": c._asdict(), "best": a, "wait": b} for c, a, b in zip(CASES, best, wait)
            ],
        },
        "restricted": {
            "no_ask": [_optimized(b, exclude=("ask",)) for b in CAPS],
            "no_offer": [_optimized(b, exclude=("offer_am", "offer_pm")) for b in CAPS],
        },
        "baselines": controls,
        "priors": _priors(best, wait),
    }
