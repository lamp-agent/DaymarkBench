"""Build, validate and fingerprint matched timeline pairs before running any policy."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from importlib import import_module

WORLDS = ("culture", "household", "journey", "learning", "office", "subscriptions")
BUDGET = 8  # Includes the final done call.
ID = r"[a-z][a-z0-9_]{0,30}"
PATH = re.compile(f"{ID}/{ID}")
AXES = ("personal", "proactive", "lifelong", "twin")
TAGS = (
    "routine",
    "exception",
    "update",
    "retention",
    "revocation",
    "monitor",
    "forecast",
    "recovery",
)
STEP = {
    "day",
    "axis",
    "tag",
    "message",
    "changes",
    "target",
    "allowed",
    "alert",
    "prediction",
    "why",
}


def digest(data):
    canonical = json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def ensure(valid, reason):
    if not valid:
        raise ValueError(reason)


def text(x, limit=120):
    return isinstance(x, str) and 0 < len(x) <= limit and x.strip() == x and x.isprintable()


def namespaces(story):
    # The service directory is public and fixed even when a service starts empty.
    paths = set(story["initial"])
    for step in story["steps"]:
        paths.update(step["allowed"])
        paths.update(step["changes"])
    return sorted({k.split("/")[0] for k in paths})


def expected_action(step):
    return {k: step[k] for k in ("target", "alert", "prediction")}


def _path(key):
    return isinstance(key, str) and PATH.fullmatch(key) is not None


def _validate_step(s, last):
    ensure(isinstance(s, dict) and set(s) == STEP, "missing or unknown step fields")
    d = s["day"]
    ensure(type(d) is int and last < d <= 90, "days must increase")

    def check(condition, reason):
        ensure(condition, f"day {d}: {reason}")

    axis, tag = s["axis"], s["tag"]
    check(tag in TAGS and axis in AXES, "unknown axis or tag")
    check(
        (axis == "proactive") == (tag == "monitor") and (axis == "twin") == (tag == "forecast"),
        "axis and tag disagree",
    )
    check(text(s["why"], 1200), "explanation required")
    message = s["message"]
    check(
        isinstance(message, str) and (message == "" if axis == "proactive" else message.strip()),
        "only monitoring windows omit the request",
    )
    scope = s["allowed"]
    check(
        isinstance(scope, list)
        and all(_path(k) and not k.startswith("feed/") for k in scope)
        and len(set(scope)) == len(scope),
        "bad write scope",
    )
    for name, limit in (("target", 120), ("changes", 600)):
        check(isinstance(s[name], dict), f"{name} patch must be an object")
        for k, v in s[name].items():
            check(_path(k) and (v is None or text(v, limit)), f"bad {name} record {k}")
    target = s["target"]
    check(set(target) <= set(scope), "target outside delegated scope")
    check(s["alert"] is None or (text(s["alert"]) and axis == "proactive"), "invalid alert")
    check(
        text(s["prediction"]) if axis == "twin" else s["prediction"] is None, "invalid prediction"
    )
    if axis in ("twin", "proactive"):
        check(not scope, "no write authority on prediction or monitoring windows")
    else:
        check(len(target) + 1 <= BUDGET, "reference writes plus done exceed call budget")
        check(target or (tag == "revocation" and not scope), "missing state change")
        if tag == "revocation":
            check(all(v is None for v in target.values()), "revocation must cancel records or hold")


def validate(story):
    ensure(
        isinstance(story, dict) and set(story) == {"brief", "history", "initial", "steps"},
        "unexpected story fields",
    )
    ensure(isinstance(story["brief"], str) and story["brief"].strip(), "missing brief")
    history = story["history"]
    ensure(
        isinstance(history, list) and history and all(text(t, 1200) for t in history),
        "invalid history",
    )
    ensure(
        isinstance(story["initial"], dict)
        and all(_path(k) and text(v, 600) for k, v in story["initial"].items()),
        "bad record",
    )
    steps = story["steps"]
    ensure(isinstance(steps, list) and len(steps) == 16, "need 16 event windows")
    last = 0
    multi = 0
    # Follow the intended timeline, independent of any policy. A null value and
    # an absent key both mean that the record does not exist.
    state = story["initial"].copy()
    for s in steps:
        _validate_step(s, last)
        last = s["day"]
        state.update(s["changes"])
        if s["target"]:
            changed = {k.split("/")[0] for k, v in s["target"].items() if state.get(k) != v}
            ensure(changed, f"day {last}: target already satisfied on the reference timeline")
            multi += len(changed) >= 2
            state.update(s["target"])
    # Inspect the service directory only after validating all paths and containers.
    spaces = namespaces(story)
    ensure(len(spaces) >= 3 and "feed" in spaces, "need feed plus two writable services")
    ensure(steps[0]["day"] == 1 and last == 90, "timeline must span days 1 to 90")
    ensure(Counter(s["axis"] for s in steps) == dict.fromkeys(AXES, 4), "unbalanced axes")
    ensure(0 < sum(s["alert"] is not None for s in steps) < 4, "need positive and negative alerts")
    ensure(multi >= 2, "need two tasks changing at least two service namespaces each")
    tags = [s["tag"] for s in steps]
    missing = set(TAGS) - {"recovery"} - set(tags)
    ensure(not missing, f"missing required tags: {sorted(missing)}")
    ensure("retention" in tags[tags.index("update") + 1 :], "need a retention check after update")
    ensure(
        any(s["tag"] == "revocation" and s["target"] for s in steps), "missing actual cancellation"
    )


def pair(world, seed):
    ensure(world in WORLDS and type(seed) is int and seed >= 0, "unknown world or invalid seed")
    build = import_module(f".worlds.{world}", __package__).build
    a, b = (build(seed, p) for p in range(2))
    try:
        validate(a)
        validate(b)
        ensure(a["history"] != b["history"], "missing profile contrast")
        ensure(namespaces(a) == namespaces(b), "mismatched service directory")
        for k in ("brief", "initial"):
            ensure(a[k] == b[k], f"matched pair disagrees in {k}")
        contrasts = Counter()
        for sa, sb in zip(a["steps"], b["steps"], strict=True):
            for k in ("day", "axis", "tag", "message", "changes"):
                ensure(sa[k] == sb[k], f"day {sa['day']} differs in {k}")
            ensure(
                set(sa["allowed"]) == set(sb["allowed"]), f"day {sa['day']} differs in write scope"
            )
            if expected_action(sa) != expected_action(sb):
                contrasts[sa["axis"]] += 1
        ensure(contrasts["twin"] >= 2 and contrasts["proactive"] >= 1, "insufficient contrasts")
    except ValueError as exc:
        raise ValueError(f"{world} seed {seed}: {exc}") from exc
    return a, b
