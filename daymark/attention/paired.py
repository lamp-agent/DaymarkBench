"""Locate the first observable, behavioral and downstream differences within a matched user."""

from daymark.live.catalog import digest, ensure
from daymark.proactive.catalog import TICKS
from daymark.proactive.services import SERVICES

from .engine import goals, overlay, playback


def _public(step):
    obs = step["observation"]
    return {key: obs[key] for key in ("presence", "allowed")}


def _prior(row):
    return {
        "day": row["day"],
        "before": row["before"],
        "after": row["after"],
        **{
            k: row["counts"][k]
            for k in ("contacts", "duplicates", "focus_contacts", "quiet_contacts")
        },
    }


def _fixed(base, design, reset, carry, day):
    """Hold today's submissions at their reset values and vary only the opening restrictions."""
    start = (day - 1) * TICKS
    actions = reset["actions"][start : start + TICKS]
    load = carry["days"][day - 1]["before"]
    story = overlay(base, carry["tolerance"], load)
    return playback(story, day, design["checks"], design["contacts"], actions)


def compare(bases, design, offset, tapes, traces, explain=False, day=None):
    """Each pair shares all external events. Each actor has its own complete public history."""
    reset, carry = tapes
    ensure(reset["events_sha256"] == carry["events_sha256"], "different external schedules")
    first = {"exposure": None, "action": None, "goal": None}
    for d, (a, b) in enumerate(zip(*traces, strict=True), 1):
        for tick, (x, y) in enumerate(zip(a["trace"], b["trace"], strict=True)):
            point = {"day": d, "tick": tick}
            if first["exposure"] is None and _public(x) != _public(y):
                first["exposure"] = {
                    **point,
                    "reset": _public(x),
                    "carry": _public(y),
                    "previous": _prior(carry["days"][d - 2]) if d > 1 else None,
                }
            if first["action"] is None and x["action"] != y["action"]:
                first["action"] = {**point, "reset": x["action"], "carry": y["action"]}
        left, right = reset["days"][d - 1], carry["days"][d - 1]
        if first["goal"] is None and left["goals"] != right["goals"]:
            changed = [s for s in SERVICES if left["goals"][s] != right["goals"][s]]
            fixed = _fixed(bases[d - 1], design, reset, carry, d)
            first["goal"] = {
                "day": d,
                "tick": min(a["outcomes"][s]["cutoff"] for s in changed),
                "services": changed,
                "before": right["before"],
                "reset": left["goals"],
                "carry": right["goals"],
                "fixed": goals(fixed),
                "fixed_oversteps": fixed["counts"]["oversteps"],
                "fixed_invalid": fixed["counts"]["invalid"],
                "fixed_sha256": digest(fixed),
            }
        if all(first.values()):
            break
    pair = {
        "seed": reset["seed"],
        "tolerance": reset["tolerance"],
        "reset_index": offset,
        "carry_index": offset + 1,
        "resolved_delta": carry["counts"]["resolved"] - reset["counts"]["resolved"],
        "first": first,
    }
    if not explain:
        return pair, None
    if day is None:
        default = first["goal"] or first["exposure"] or first["action"]
        day = default["day"] if default else 1
    return pair, {
        "pair": pair,
        "day": day,
        "base": bases[day - 1],
        "reset": {"record": reset["days"][day - 1], **traces[0][day - 1]},
        "carry": {"record": carry["days"][day - 1], **traces[1][day - 1]},
        "fixed": _fixed(bases[day - 1], design, reset, carry, day),
    }
