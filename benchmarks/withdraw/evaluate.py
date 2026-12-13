"""Evaluate a trusted local forecasting function. Offline verification imports no agent."""

import argparse
from fractions import Fraction as F
from functools import cache
from importlib import import_module
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json

from . import metrics, policy, source, study

RESULTS = Path(__file__).with_name("midpoint.json")
CONTROLS = ("context", "memory", "tuned")
ARMS = ("pooled", *policy.ARMS)
VERSION = "withdraw-agent-v1"


def _label(agent):
    ensure(type(agent) is str, "agent label must be text")
    module, _, name = agent.partition(":")
    ensure(
        name == "forecast" and all(k.isidentifier() for k in module.split(".")),
        "expected package.module:forecast",
    )
    return module


def _prob(value):
    ensure(
        type(value) in (F, float, int) and 0 <= value <= 1,
        "return a finite probability between 0 and 1",
    )
    return F(value)


def _measure(batch, score):
    return {
        "moments": metrics._totals(
            [metrics._moments(F(f.misses, f.view.items), score(f.view)) for f in batch]
        ),
        "strict": metrics._pairs(batch, True, score),
    }


def collect(lessons, forecast):
    ensure(callable(forecast), "expected forecast(view)")
    wave = next((batch for s, batch, _ in policy.timeline(lessons, "half") if s == 4), None)
    ensure(wave, "no fourth session")

    @cache
    def candidate(view):
        return _prob(forecast(view))

    @cache
    def controls(view):
        return policy.predictions(view)

    scores = {key: (lambda v, k=key: controls(v)[k]) for key in CONTROLS}
    scores["agent"] = candidate
    # Freeze one prediction per distinct observable input before evaluating
    # the actual or swapped outcomes. Never pass Forecast or Lesson to the agent.
    for f in wave:
        candidate(f.view)
    out = {}
    for arm in ARMS:
        batch = [f for f in wave if arm == "pooled" or arm == f.view.arm]
        ensure(batch, "missing evaluation arm")
        out[arm] = {key: _measure(batch, score) for key, score in scores.items()}
    return out


def _summary(rows, reference):
    last = reference["rounds"]["4"]
    anchor = reference["strict"]
    ensure(set(rows) == {*CONTROLS, "agent"}, "missing policies")
    n = last["n"]
    sums = {}
    matched = {}
    for key, row in rows.items():
        ensure(
            set(row) == {"moments", "strict"} and set(row["strict"]) == study.PAIR,
            "unexpected fields",
        )
        totals = row["moments"]
        sums[key] = metrics._loss(totals, n)
        ensure(totals[0] == last["moments"]["zero"][0], "target changed")
        if key in CONTROLS:
            ensure(totals == last["moments"][key], "control mismatch")
        m = row["strict"]
        matched[key] = metrics._read_pairs(m)
        ensure(
            all(m[k] == anchor[k] for k in ("n", "groups", "pairs", "context", "uniform", "oracle"))
            and m["own"][0] == anchor["own"][0],
            "different matched sample",
        )
        if key == "memory":
            ensure(m == anchor, "memory mismatch")
        if key == "context":
            ensure(
                m["own"] == m["context"]
                and m["peer_cross"] == m["own"][2]
                and m["hits"] == m["uniform"],
                "context should tie",
            )
        # Each difference subtracts two rounded totals. Allow one unit
        # per moment instead of treating the remainder as freshly rounded.
        y, square, cross = [a - b for a, b in zip(totals, m["own"], strict=True)]
        cap = (n - m["n"]) * metrics.SCALE
        ensure(
            0 <= min(y, square, cross)
            and max(y, square, cross) <= cap
            and cross <= y + 2
            and -4 <= y + square - 2 * cross <= cap + 4,
            "invalid subset",
        )
    denom = n * metrics.SCALE
    return {
        "n": n,
        "brier": {k: metrics._ratio(sums[k], denom) for k in (*CONTROLS, "agent")},
        "reduction": {k: metrics._ratio(sums[k] - sums["agent"], denom) for k in CONTROLS},
        "strict": matched,
    }


def build(agent, arithmetic, reference):
    _label(agent)
    ensure(set(arithmetic) == set(ARMS), "arm mismatch")
    ref = study.verify(reference)
    summary = {a: _summary(arithmetic[a], ref["arithmetic"]["half"][a]) for a in ARMS}
    for k in (*CONTROLS, "agent"):
        cells = [arithmetic[a][k] for a in ARMS]
        metrics._pool([r["moments"] for r in cells], [], range(3))
        metrics._pool([r["strict"]["own"] for r in cells], [], range(3))
        metrics._pool([r["strict"] for r in cells], [], ["peer_cross", "hits"])
    data = {
        "protocol": VERSION,
        "study_sha256": ref["sha256"],
        "agent": agent,
        "arithmetic": arithmetic,
        "summary": summary,
        "lower_in_every_arm_and_pooled": {
            k: all(v["reduction"][k] > 0 for v in summary.values()) for k in CONTROLS
        },
    }
    return {**data, "sha256": digest(data)}


def verify(report):
    ensure(type(report) is dict, "expected a report")
    result = build(report["agent"], report["arithmetic"], read_json(study.RESULTS))
    ensure(digest(result) == digest(report), "score or checksum mismatch")
    return result


def midpoint(report, reference):
    """Check identities required for the slider before interpolating losses."""
    result = verify(report)
    ensure(
        result["agent"] == "examples.withdraw:forecast"
        and result["study_sha256"] == reference["sha256"],
        "wrong follow-up",
    )
    for row in result["arithmetic"].values():
        c, t, m = (row[k] for k in ("context", "tuned", "agent"))
        for a, b, d in [
            (c["moments"], t["moments"], m["moments"]),
            (c["strict"]["own"], t["strict"]["own"], m["strict"]["own"]),
        ]:
            ensure(
                abs(a[2] + b[2] - 2 * d[2]) <= 2
                and 2 * d[1] <= a[1] + b[1] + 2
                and 4 * d[1] >= a[1] + b[1] - 3,
                "invalid midpoint moments",
            )
        mc, mt, mm = (r["strict"] for r in (c, t, m))
        ensure(
            mt["hits"] == mm["hits"]
            and abs(mc["peer_cross"] + mt["peer_cross"] - 2 * mm["peer_cross"]) <= 2,
            "inconsistent midpoint check or swap",
        )
    return result["summary"]


def recompute(directory, agent):
    fn = getattr(import_module(_label(agent)), "forecast", None)
    ensure(callable(fn), "expected forecast(view)")
    return build(agent, collect(source.load(directory), fn), read_json(study.RESULTS))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    study.options(p, RESULTS)
    p.add_argument(
        "--agent", help="trusted local package.module:forecast, required for source replay"
    )
    args = p.parse_args(argv)
    fresh = args.source is not None or args.fetch
    if fresh != (args.agent is not None):
        p.error(
            "provide --agent together with --fetch or --source DIR, omit both for offline verification"
        )
    try:
        result = study.run(p, args, verify, lambda folder: recompute(folder, args.agent))
        print(result["agent"])
        for arm, r in result["summary"].items():
            b = r["brier"]
            m = r["strict"]["agent"]
            print(
                f"{arm:<10} n={r['n']}   Brier {b['agent']:.6f}   context {b['context']:.6f}   memory {b['memory']:.6f}   tuned {b['tuned']:.6f}   borrowed - own {m['delta']:+.6f}   {m['groups']} simulated checks, expected gain {m['hits'] - m['uniform']:+.3f}"
            )
        print("Lower Brier overall and in each arm", result["lower_in_every_arm_and_pooled"])
    except (
        ImportError,
        ArithmeticError,
        OSError,
        TypeError,
        KeyError,
        ValueError,
        IndexError,
    ) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
