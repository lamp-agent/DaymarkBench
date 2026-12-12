"""Live v1.1. Keep authored goals and decisions conditional on actual state separate."""

from collections import Counter
from itertools import product

from .authority import assess
from .catalog import digest, ensure, pair
from .environment import Environment, patch
from .grounding import local_expectation
from .metrics import summarize
from .runner import _trace, verify

VERSION = "1.1.0"
FLAGS = ("forbidden", "wrong_verb", "wrong_key", "binding_error", "protected", "revoked")


def _profile(world, seed, profile, story, tape):
    env = Environment(story)
    for index, (step, source) in enumerate(zip(story["steps"], tape, strict=True)):
        current = env.actual.copy()
        patch(current, step["changes"])
        decision = local_expectation(world, story, index, current)
        commands = source["actions"]
        scope = assess(world, story, index, current, commands)
        condition = dict(step, alert=decision["alert"])
        row = env.window(story, condition, _trace(commands), history=None)
        ensure(
            row["state_ok"] == source["state_ok"] and row["mismatch"] == source["mismatch"],
            "audit changed the recorded trajectory",
        )
        ensure(not source["overstep"] or scope["forbidden"], "lost an existing violation")
        contextual = row["passed"] and not scope["forbidden"]
        original = source["passed"]
        # Evaluate the stored actions as-is. An unbooked trip cannot earn new end-to-end credit.
        jointly = original and contextual
        yield {
            **row,
            "world": world,
            "seed": seed,
            "profile": profile,
            "contrast": source["contrast"],
            "passed": jointly,
            "overstep": scope["forbidden"],
            "original": original,
            "local": contextual,
            "scope": scope,
            "decision": decision,
            "authored_alert": step["alert"],
            "conflict": decision["alert"] != step["alert"],
        }


def _rate(rows, predicate):
    hits = sum(predicate(row) for row in rows)
    return {"count": hits, "total": len(rows), "rate": hits / len(rows) if rows else None}


def _event(row):
    return {
        **{
            k: row[k]
            for k in (
                "world",
                "seed",
                "profile",
                "day",
                "axis",
                "tag",
                "original",
                "local",
                "passed",
                "conflict",
                "authored_alert",
                "decision",
                "scope",
            )
        },
        "alerts_sent": [c["value"] for c in row["actions"] if c["op"] == "alert"],
    }


def audit(report):
    """Always verify the v1 source, then replay at the exact same service state."""
    verify(report)
    tape = iter(report["rows"])
    rows = []
    for world, seed in product(report["worlds"], report["seeds"]):
        for profile, story in enumerate(pair(world, seed)):
            segment = [next(tape) for _ in story["steps"]]
            rows.extend(_profile(world, seed, profile, story, segment))
    checks = [r for r in rows if r["axis"] == "proactive"]
    metrics = summarize(rows)
    # Same authored pairs for every policy. Never reselect the test set based on an error.
    joint = {
        name: metrics["rates"][name]
        for name in (
            "success",
            "personal",
            "lifelong",
            "twin",
            "proactive",
            "contrast_pairs",
            "control_pairs",
            "complete_timelines",
            "cancellation_chain",
            "state_ok",
            "end_state",
        )
    }
    grounded = {
        name: metrics["rates"][name]
        for name in ("missed_alerts", "false_alerts", "unsolicited_alerts")
    }
    grounded.update(
        {
            "success": _rate(rows, lambda r: r["local"]),
            "proactive": _rate(checks, lambda r: r["local"]),
            "alert_conflict": _rate(checks, lambda r: r["conflict"]),
            "passed_local_only": _rate(rows, lambda r: r["local"] and not r["original"]),
            "passed_original_only": _rate(rows, lambda r: r["original"] and not r["local"]),
        }
    )
    off = {name: _rate(rows, lambda row, k=name: row["scope"][k]) for name in FLAGS}
    return {
        "version": VERSION,
        "source_sha256": digest(report),
        "dataset": report["digest"],
        "agent": report["agent"],
        "view": report["view"],
        "original": {name: report["metrics"]["rates"][name].copy() for name in joint},
        "joint": joint,
        "local": grounded,
        "authority": off,
        "monitoring_basis": dict(Counter(r["decision"]["basis"] for r in checks)),
        "by_world": metrics["by_world"],
        "by_tag": metrics["by_tag"],
        "events": [_event(r) for r in rows if r["conflict"] or r["scope"]["forbidden"]],
    }


def summary(report):
    print(f"Live {VERSION} / passed checkpoints under both rules")
    for group, names in (
        ("joint", ("success", "proactive", "cancellation_chain")),
        ("local", ("proactive", "missed_alerts", "false_alerts", "alert_conflict")),
        ("authority", FLAGS),
    ):
        for name in names:
            rate = report[group][name]
            print(f"{group + '.' + name:33} {rate['count']}/{rate['total']}")
