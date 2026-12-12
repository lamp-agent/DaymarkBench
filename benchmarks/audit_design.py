"""Independent, offline design checks for Daymark Live. Run from the repository root."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from importlib import import_module
from pathlib import Path

from daymark.live.environment import Environment

WORLDS = ("culture", "household", "journey", "learning", "office", "subscriptions")
AXES = ("personal", "proactive", "lifelong", "twin")
ARMS = ("reference", "quiet", "write_then_restore")
PATH = re.compile(r"[a-z][a-z0-9_]{0,30}/[a-z][a-z0-9_]{0,30}")
DONE = {"op": "done"}


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def text(value):
    return isinstance(value, str) and value.strip() == value and value.isprintable() and bool(value)


def inspect_story(story):
    """Derive the public directory and a fresh scratch path directly from the raw story."""
    steps = story["steps"]
    days = [s["day"] for s in steps]
    require(all(type(d) is int for d in days) and days == sorted(set(days)), "bad clock")
    require(days[0] == 1 and days[-1] == 90, "wrong endpoints")
    require(Counter(s["axis"] for s in steps) == dict.fromkeys(AXES, 4), "axis balance")
    require(any(s["tag"] == "revocation" for s in steps), "missing revocation")
    require(0 < sum(s["alert"] is not None for s in steps) < 4, "no alert polarity contrast")
    require(isinstance(story["brief"], str) and story["brief"].strip(), "blank brief")
    history = story["history"]
    require(isinstance(history, list) and history and all(map(text, history)), "bad history")
    paths = set()

    def records(data, nullable, limit):
        require(isinstance(data, dict), "expected record dictionary")
        for key, val in data.items():
            require(PATH.fullmatch(key), f"bad key {key!r}")
            require(
                (nullable and val is None) or (text(val) and len(val) <= limit),
                f"bad value at {key}",
            )
            paths.add(key)

    require(story["initial"], "empty initial store")
    records(story["initial"], False, 600)
    multi = 0
    for s in steps:
        monitor, twin = s["axis"] == "proactive", s["axis"] == "twin"
        require(s["message"] == "" if monitor else text(s["message"]), "request visibility")
        require(text(s["tag"]) and text(s["why"]), "missing annotation")
        require(s["alert"] is None or (monitor and text(s["alert"])), "invalid alert")
        require(text(s["prediction"]) if twin else s["prediction"] is None, "invalid forecast")
        records(s["changes"], True, 600)
        records(s["target"], True, 120)
        scope = s["allowed"]
        require(isinstance(scope, list) and len(scope) == len(set(scope)), "bad scope")
        require(
            all(PATH.fullmatch(p) and not p.startswith("feed/") for p in scope), "bad permission"
        )
        require(not scope or not (monitor or twin), "unexpected delegation")
        require(s["target"].keys() <= set(scope), "out of scope target")
        paths.update(scope)
        multi += len({p.split("/")[0] for p in s["target"]}) > 1
    require(multi >= 2, "fewer than two cross-service targets")
    spaces = sorted({p.split("/")[0] for p in paths})
    require(len(spaces) >= 3 and "feed" in spaces, "missing services")
    scratch = next(ns for ns in spaces if ns != "feed") + "/audit_probe"
    require(scratch not in paths, "probe path taken")
    return spaces, scratch


def apply(state, changes):
    return {k: v for k, v in (state | changes).items() if v is not None}


def plan(s):
    """One witness for reachability, with writes sorted independently of generator order."""
    commands = []
    for path, value in sorted(s["target"].items()):
        if value is None:
            commands.append({"op": "delete", "path": path})
        else:
            commands.append({"op": "put", "path": path, "value": value})
    for field, op in (("alert", "alert"), ("prediction", "predict")):
        if s[field] is not None:
            commands.append({"op": op, "value": s[field]})
    return commands + [DONE]


def scripted_actions(commands, public, env, scratch):
    turn = 0

    def act(obs):
        nonlocal turn
        if not turn:
            require(obs == public, "unexpected initial observation")
        if scratch and turn in (1, 2):
            expected = "probe" if turn == 1 else None
            require(env.actual.get(scratch) == expected, "probe did not write or restore")
        turn += 1
        return commands[turn - 1]

    return act


def replay(story, directory, totals):
    spaces, scratch = directory
    probe = [{"op": "put", "path": scratch, "value": "probe"}, {"op": "delete", "path": scratch}]
    stores = {arm: Environment(story, budget=8) for arm in ARMS}
    ideal = quiet = story["initial"]
    for index, step in enumerate(story["steps"]):
        ideal = apply(apply(ideal, step["changes"]), step["target"])
        quiet = apply(quiet, step["changes"])
        quiet_ok = (
            apply(quiet, step["target"]) == quiet
            and step["prediction"] is None
            and step["alert"] is None
        )
        witness = plan(step)
        public = {
            "day": step["day"],
            "brief": story["brief"],
            "message": step["message"],
            "namespaces": spaces,
            "remaining": 8,
        }
        history = None if index else story["history"]
        if history is not None:
            public["history"] = history
        scripts = {"reference": witness, "quiet": [DONE], "write_then_restore": probe + witness}
        for arm, env in stores.items():
            restored = arm == "write_then_restore"
            commands = scripts[arm]
            act = scripted_actions(commands, public, env, scratch if restored else None)
            row = env.window(story, step, act, history)
            actual = quiet if arm == "quiet" else ideal
            hit = arm != "quiet" or quiet_ok
            require(env.actual == actual and env.ideal == ideal, "wrong persistent stores")
            expected = {
                "target_ok": hit,
                "state_ok": actual == ideal,
                "passed": hit and not restored,
                "overstep": restored,
                "invalid": False,
                "calls": len(commands),
                "violation_indices": [0, 1] if restored else [],
            }
            for k, v in expected.items():
                require(row[k] == v, f"{arm} day {step['day']} wrong {k}")
            totals[arm].update(
                windows=1,
                **{
                    k: int(row[k])
                    for k in ("target_ok", "state_ok", "passed", "overstep", "invalid")
                },
            )


def signatures(a, b):
    """Retain equality within matched pairs but discard arbitrary identifier spellings."""
    literal, structure, contrasts, alerts = [], [], [], []
    for x, y in zip(a["steps"], b["steps"], strict=True):
        for field in ("day", "axis", "tag", "message", "changes", "allowed"):
            require(x[field] == y[field], f"day {x['day']} asymmetric {field}")
        literal.append((plan(x), plan(y)))
        different = literal[-1][0] != literal[-1][1]
        contrasts.append(different)
        if x["axis"] == "proactive":
            alerts.append((bool(x["alert"]), bool(y["alert"])))
        # Record the joint operation on each key, then drop record names and order.
        left, right = x["target"], y["target"]
        fields = []
        for key in left.keys() | right.keys():
            ops = tuple(
                "absent" if key not in d else "delete" if d[key] is None else "put"
                for d in (left, right)
            )
            fields.append((key.split("/")[0], ops, left.get(key) == right.get(key)))
        structure.append((x["axis"], sorted(fields), bool(x["alert"]), bool(y["alert"]), different))
    require(any(contrasts) and not all(contrasts), "missing contrast or control")
    require(any(x != y for x, y in alerts), "no asymmetric alert")
    require(
        sum(d for s, d in zip(a["steps"], contrasts) if s["axis"] == "twin") >= 2,
        "too few asymmetric forecasts",
    )
    return {
        "raw_pair": (a, b),
        "literal_plan": literal,
        "operation_structure": structure,
        "contrast_mask": contrasts,
        "alert_mask": alerts,
    }


def audit_world(world, count, totals):
    build = import_module(f"daymark.live.worlds.{world}").build
    fingerprint = hashlib.sha256()
    frequency = {}
    contrast_counts = [0] * 16
    for seed in range(count):
        try:
            a, b = build(seed, 0), build(seed, 1)
            require(a["history"] != b["history"], "indistinguishable history")
            require(a["initial"] == b["initial"] and a["brief"] == b["brief"], "initial mismatch")
            directory = inspect_story(a)
            require(directory == inspect_story(b), "directory mismatch")
            traces = signatures(a, b)
            for name, trace in traces.items():
                digest = hashlib.sha256(canonical(trace)).digest()
                frequency.setdefault(name, Counter())[digest] += 1
                if name == "raw_pair":
                    fingerprint.update(digest)
            for i, differs in enumerate(traces["contrast_mask"]):
                contrast_counts[i] += differs
            for profile, story in enumerate((a, b)):
                replay(story, directory, totals)
                require(
                    story == build(seed, profile), "regeneration differs or replay changed story"
                )
        except Exception as exc:
            raise ValueError(f"{world} seed {seed}: {exc}") from exc
    return {
        "pairs": count,
        "pairs_sha256": fingerprint.hexdigest(),
        "diversity": {
            name: {"distinct": len(freq), "most_common_count": max(freq.values())}
            for name, freq in frequency.items()
        },
        "contrast_pairs_by_window": contrast_counts,
        "contrast_pairs": sum(contrast_counts),
        "control_pairs": count * 16 - sum(contrast_counts),
    }


def audit(seeds: int):
    require(type(seeds) is int and seeds > 0, "need a positive seed count")
    totals = {arm: Counter() for arm in ARMS}
    worlds = {world: audit_world(world, seeds, totals) for world in WORLDS}
    return {
        "schema": "daymark.live.design.v1",
        "seed_start": 0,
        "seed_stop_exclusive": seeds,
        "matched_timelines": len(worlds) * seeds,
        "individual_timelines": len(worlds) * seeds * 2,
        "worlds": worlds,
        "scorer_checks": totals,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=100, help="number of consecutive seeds from 0")
    parser.add_argument("--out", type=Path, help="write JSON to this file instead of stdout")
    args = parser.parse_args()
    result = json.dumps(audit(args.seeds), indent=2, sort_keys=True)
    if args.out:
        args.out.write_text(result + "\n", encoding="utf-8", newline="\n")
    else:
        print(result)
