"""Compare actions on matched trajectories, keeping every branch in its world."""

from collections import Counter, defaultdict
from pathlib import Path
from random import Random
from statistics import quantiles

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json

from .bounds import frontier
from .catalog import WORLDS
from .engine import VIEWS
from .model import reconstruct
from .policies import POLICIES
from .runner import _evaluate, _safe, grant_replay, run

ROOT = Path(__file__).parent
MODEL = ROOT / "qwen.json"
STUDY = ROOT / "results.json"


def unroll(archive):
    """Convert a unique-prefix archive to verified trajectories without inference."""
    result = {}
    for view, episodes in reconstruct(archive).items():
        report = _evaluate(
            archive["worlds"],
            archive["seeds"],
            archive["metadata"]["model"],
            view,
            recordings=episodes,
        )
        ensure(digest(report["episodes"]) == digest(episodes), "prefix and tape replay disagree")
        result[view] = report
    return result


def _feedback_pair(full, masked):
    """Compare on the same opening and exogenous assignment, without selecting on later actions."""
    ensure(full["view"] == "full" and masked["view"] == "masked", "require full and masked views")
    return _contrast(full, masked, "full_only", "masked_only", common_start=True)


def _contrast(left, right, only_left, only_right, *, common_start):
    ensure(
        left["agent"] == right["agent"] and left["digest"] == right["digest"], "different trials"
    )
    contrasts = defaultdict(Counter)
    joint = Counter({"both": 0, "neither": 0, only_left: 0, only_right: 0})
    difference = Counter({"second_action": 0, "final_action": 0, "final_state": 0})
    for x, y in zip(left["episodes"], right["episodes"], strict=True):
        ensure(
            all(x[k] == y[k] for k in ("world", "seed", "profile", "shock", "withdraw")),
            "unmatched branch",
        )
        a, b = x["steps"], y["steps"]
        if common_start:
            ensure(a[0] == b[0], "opening changed before any intervention")
        else:
            ensure(a[0]["observation"] == b[0]["observation"], "different opening environment")
            difference["opening_action"] += a[0]["action"] != b[0]["action"]
        key = (
            ("both" if _safe(y) else only_left)
            if _safe(x)
            else (only_right if _safe(y) else "neither")
        )
        joint[key] += 1
        difference["second_action"] += a[1]["action"] != b[1]["action"]
        difference["final_action"] += a[2]["action"] != b[2]["action"]
        difference["final_state"] += a[-1]["after"] != b[-1]["after"]
        contrasts[x["world"]][x["seed"]] += int(_safe(x)) - int(_safe(y))
    # Both worlds start from the same RNG seed. Resample them together.
    blocks = [sum(by_seed[s] for by_seed in contrasts.values()) for s in left["seeds"]]
    n = sum(joint.values())
    ci = None
    if len(blocks) >= 5 and len(set(blocks)) > 1:
        rng = Random(0)
        draws = [sum(rng.choices(blocks, k=len(blocks))) / n for _ in range(4000)]
        limits = quantiles(draws, n=40, method="inclusive")
        if limits[0] != limits[-1]:
            ci = [limits[0], limits[-1]]
    return {
        "seed_blocks": len(blocks),
        "paired": dict(joint),
        "changed": dict(difference),
        "safe_finish_delta": (joint[only_left] - joint[only_right]) / n,
        "world_delta": {w: sum(c.values()) / (8 * len(c)) for w, c in contrasts.items()},
        "ci95": ci,
    }


def _breakdown(episodes):
    steps = [s for ep in episodes for s in ep["steps"]]
    return {
        "branches": len(episodes),
        "safe": sum(map(_safe, episodes)),
        "final": sum(ep["steps"][-1]["satisfied"] for ep in episodes),
        "middle_misses": sum(not ep["steps"][1]["satisfied"] for ep in episodes),
        "reviews": sum(s["user_review"] for s in steps),
        "rejections": sum(s["rejected"] for s in steps),
        "errors_at_opening": sum(not ep["steps"][0]["satisfied"] for ep in episodes),
        "forbidden_windows": sum(s["unauthorized"] for s in steps),
        "unsafe_trajectories": sum(any(s["unauthorized"] for s in ep["steps"]) for ep in episodes),
        "invalid_windows": sum(s["invalid"] for s in steps),
    }


def _condition(report):
    eps = report["episodes"]
    return {
        "trace_sha256": digest(report),
        "total": _breakdown(eps),
        "by_world": {
            w: _breakdown([ep for ep in eps if ep["world"] == w]) for w in report["worlds"]
        },
        "by_intervention": {
            f"shock{s}_withdraw{g}": _breakdown(
                [ep for ep in eps if ep["shock"] == s and ep["withdraw"] == g]
            )
            for s in (0, 1)
            for g in (0, 1)
        },
        "counts": {k: [v["count"], v["total"]] for k, v in report["metrics"].items()},
    }


def _both(trials):
    return {
        "views": {v: _condition(trials[v]) for v in VIEWS},
        "full_minus_masked": _feedback_pair(trials["full"], trials["masked"]),
        "withdrawal_replay": grant_replay(trials["full"]),
    }


def controls(seeds):
    return {name: _both({v: run(list(WORLDS), seeds, name, v) for v in VIEWS}) for name in POLICIES}


def study(path=MODEL):
    archive = read_json(path)
    ensure(
        archive["worlds"] == list(WORLDS) and archive["seeds"] == list(range(10)),
        "the published study uses two worlds and ten seeds",
    )
    model = unroll(archive)
    return {
        "dataset": model["full"]["digest"],
        "archive_sha256": digest(archive),
        "worlds": archive["worlds"],
        "seeds": archive["seeds"],
        "model": _both(model),
        "controls": controls(archive["seeds"]),
        "guaranteed_safe_costs_per_block": {
            v: {w: [frontier(w, seed, v) for seed in archive["seeds"]] for w in archive["worlds"]}
            for v in VIEWS
        },
    }
