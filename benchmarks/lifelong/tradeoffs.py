"""Compare expanding, rolling and initial histories on registered annual desk forecasts."""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import median

from daymark.lifelong import tradeoffs as model
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_text

HERE = Path(__file__).resolve().parent
PLAN = HERE / "TRADEOFFS_PLAN.md"
RESULTS = HERE / "tradeoffs.json"
SEEDS = tuple(range(45000, 45064))
WINDOWS = {
    "year": (-model.DAYS, model.DAYS),
    "main": (0, 180),
    "transition": (0, 120),
    "after": (120, 180),
    "reversal": (150, 270),
}


def streak(path):
    """First qualifying window start. None means no observed qualifying window."""
    plateau = [s["passed"] for s in path if 120 <= s["t"] < 180]
    ensure(len(plateau) == 60, "incomplete follow-up")
    return next((i for i in range(47) if sum(plateau[i : i + 14]) >= 12), None)


def _count(rows):
    return {
        "days": len(rows),
        "passed": sum(s["passed"] for s in rows),
        "invalid": sum(not s["valid"] for s in rows),
        "excess_120": sum(s["excess_120"] for s in rows),
    }


def _checks(path):
    observations = [s["observation"] for s in path]
    for i, obs in enumerate(observations):
        ensure(
            set(obs) == {"service", "day", "feedback", "job", "offers"}
            and obs["service"] == "desk"
            and obs["day"] == i + 1,
            "unexpected forecast input",
        )
        prev = observations[i - 1] if i else None
        expected = None
        if i and i % 7 == 0:
            expected = {
                "day": i,
                "job": prev["job"],
                "offers": prev["offers"],
                "id": path[i - 1]["optimal"][0],
            }
        ensure(obs["feedback"] == expected, "wrong choice or feedback date")
    return observations


def _path(path):
    counts = {
        name: _count([s for s in path if low <= s["t"] < high])
        for name, (low, high) in WINDOWS.items()
    }
    ensure(counts["year"]["days"] == 365, "incomplete year")
    for k in counts["main"]:
        ensure(
            counts["main"][k] == counts["transition"][k] + counts["after"][k],
            "inconsistent evaluation windows",
        )
    return {"counts": counts, "delay": streak(path)}


def opening(seed):
    result = {"seed": seed, "agents": {}}
    histories = {}
    for arm in model.ARMS:
        record, paths = model.run_with_traces(arm, seed)
        ensure(model.verify(record) == record, "forecast replay differs")
        for field in ("start", "opening_sha256"):
            ensure(result.setdefault(field, record[field]) == record[field], "different calendar")
        ensure(record["summary"]["feedback"] == 8 * 52, "incomplete weekly feedback")
        groups = {}
        paired = dict(zip(model.BRANCHES, paths, strict=True))
        for (profile, direction), path in paired.items():
            observations = _checks(path)
            # All arms have seen at most eight weekly answers through day 63.
            check = (observations, [s["selected"] for s in path[:63]])
            key = profile, direction
            ensure(histories.setdefault(key, check) == check, "unmatched information or prefix")
            groups.setdefault(profile, {})[direction] = _path(path)
        for direction in model.DIRECTIONS:
            early = result["start"]
            ramp = paired["ramp", direction]
            for profile in model.PROFILES:
                ensure(paired[profile, direction][:early] == ramp[:early], "early profile effect")
            ensure(
                paired["return", direction][: early + 150] == ramp[: early + 150],
                "reversal changed earlier history",
            )
        result["agents"][arm] = {"record_sha256": record["sha256"], "profiles": groups}
    return result


def _uncertainty(changes, denominator):
    """Resample openings, preserving all paths and the zero differences."""
    n = len(changes)
    rng = Random(314159)
    scale = 100 / (n * denominator)
    draws = sorted(sum(rng.choices(changes, k=n)) for _ in range(4000))
    return {
        "points": round(scale * sum(changes), 6),
        "ci95": [round(scale * draws[i], 6) for i in (99, 3899)],
        "gains": sum(c > 0 for c in changes),
        "ties": changes.count(0),
        "losses": sum(c < 0 for c in changes),
    }


def _delay(delays):
    observed = [d for d in delays if d is not None]
    return {
        "paths": len(delays),
        "reached": len(observed),
        "unreached": len(delays) - len(observed),
        "median_observed_days": median(observed) if observed else None,
    }


def _arm(rows, arm, profile):
    directions, delays = {}, []
    totals = {name: Counter() for name in WINDOWS}
    for direction in model.DIRECTIONS:
        by_direction = {name: Counter() for name in WINDOWS}
        for row in rows:
            cell = row["agents"][arm]["profiles"][profile][direction]
            if profile == "ramp":
                delays.append(cell["delay"])
            for name in WINDOWS:
                totals[name].update(cell["counts"][name])
                by_direction[name].update(cell["counts"][name])
        directions[direction] = {k: dict(counts) for k, counts in by_direction.items()}
    info = {"combined": {k: dict(v) for k, v in totals.items()}, "directions": directions}
    if delays:
        info["streak"] = _delay(delays)
    return info


def _change(row, profile):
    def matches(arm):
        paths = row["agents"][arm]["profiles"][profile]
        return sum(paths[d]["counts"]["main"]["passed"] for d in model.DIRECTIONS)

    return matches("recent") - matches("all")


def aggregate(rows):
    ensure(rows and len({r["seed"] for r in rows}) == len(rows), "empty or repeated opening")
    ensure(len({r["opening_sha256"] for r in rows}) == len(rows), "repeated stream")
    profiles = {}
    stable = [_change(row, "steady") for row in rows]
    for profile in model.PROFILES:
        arms = {arm: _arm(rows, arm, profile) for arm in model.ARMS}
        ensure(
            all(a["combined"]["main"]["days"] == 360 * len(rows) for a in arms.values()),
            "inconsistent exposure",
        )
        changes = [_change(row, profile) for row in rows]
        profiles[profile] = {
            "arms": arms,
            "recent_minus_all": _uncertainty(changes, 360),
            "contrast_minus_steady": _uncertainty(
                [a - b for a, b in zip(changes, stable, strict=True)], 360
            ),
        }
    return profiles


def study(*, progress=False):
    rows = []
    for i, seed in enumerate(SEEDS, 1):
        rows.append(opening(seed))
        if progress and (i == 1 or i % 8 == 0):
            print(f"{i}/{len(SEEDS)} openings replayed", flush=True)
    result = {
        "protocol": "lifelong-tradeoffs-study-1",
        "simulation": model.VERSION,
        "plan_sha256": sha256(PLAN.read_text(encoding="utf-8").encode()).hexdigest(),
        "primary": {"profile": "ramp", "window": [0, 180], "contrast": "recent_minus_all"},
        "profiles": aggregate(rows),
        "openings": rows,
    }
    return {**result, "sha256": digest(result)}


def main(argv=None):
    import json

    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--verify", type=Path, nargs="?", const=RESULTS)
    cli.add_argument("--progress", action="store_true")
    args = cli.parse_args(argv)
    try:
        if args.out:
            ensure(not args.out.exists(), "choose a new output file")
        result = study(progress=args.progress)
        if args.verify:
            ensure(digest(read_json(args.verify)) == digest(result), "study archive differs")
        else:
            write_text(args.out, json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        cli.error(str(exc))
    for name, row in result["profiles"].items():
        counts = {k: v["combined"]["main"]["passed"] for k, v in row["arms"].items()}
        print(name, counts, row["recent_minus_all"])
    print("SHA-256", result["sha256"])


if __name__ == "__main__":
    main()
