"""Replay the withdrawal study. Only --fetch accesses the network."""

import argparse
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import metrics, policy, source

VERSION = "withdraw-v1"
RESULTS = Path(__file__).with_name("results.json")
STUDY = "Bastani et al. (2025), doi:10.1073/pnas.2422633122"
FLOW = ("population", "absent", "empty", "n", "items", "classes", "cold")
PAIR = {"n", "groups", "pairs", "own", "context", "peer_cross", "hits", "uniform", "oracle"}


def _check_scenarios(data):
    ensure(set(data) == set(policy.SCENARIOS), "scenario mismatch")
    for arm in ("pooled", *policy.ARMS):
        variants = [data[key][arm] for key in ("zero", "half", "full", "all")]
        for variant in variants:
            ensure(set(variant) == {"rounds", "strict", "relaxed"}, "unexpected fields")
            for match in ("strict", "relaxed"):
                ensure(set(variant[match]) == PAIR, "unexpected match fields")
        for s in ("2", "3", "4"):
            rows = [v["rounds"][s] for v in variants]
            fields = {*FLOW, "misses", "positive", "weights", "moments", "class_sum", "deletion"}
            ensure(all(set(r) == fields for r in rows), "unexpected round fields")
            for k in (*FLOW, "misses"):
                values = [r[k] for r in rows]
                ensure(
                    values[0] <= values[1] <= values[2] and values[1] <= values[3],
                    "inconsistent thresholds or population",
                )
                if k != "misses":
                    ensure(values[0] == values[2], "threshold changed eligibility")
        for m in ("strict", "relaxed"):
            for k in ("n", "groups", "pairs"):
                a, b, c, d = [v[m][k] for v in variants]
                ensure(a == b == c and b <= d, "matching changed across thresholds")


def build(arithmetic):
    _check_scenarios(arithmetic)
    views = {k: metrics.summarize(arithmetic[k]) for k in policy.SCENARIOS}
    data = {
        "protocol": VERSION,
        "study": STUDY,
        "revision": source.REVISION,
        "files": source.HASHES.copy(),
        "scale": metrics.SCALE,
        "arithmetic": arithmetic,
        "summary": views,
        "tests": {k: metrics.passed(v) for k, v in views.items()},
    }
    return {**data, "sha256": digest(data)}


def recompute(directory):
    lessons = source.load(directory)
    return build({k: metrics.collect(lessons, k) for k in policy.SCENARIOS})


def verify(report):
    ensure(type(report) is dict, "expected a report")
    replay = build(report["arithmetic"])
    ensure(digest(replay) == digest(report), "score or checksum mismatch")
    return replay


def options(p, default=RESULTS):
    src = p.add_mutually_exclusive_group()
    src.add_argument("--source", type=Path, help="directory containing the three pinned CSV files")
    src.add_argument("--fetch", action="store_true", help="read the three original files in memory")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new aggregate file, requires --source or --fetch")
    mode.add_argument("--verify", type=Path, nargs="?", const=default, metavar="FILE")


def run(p, args, validate, compute):
    fresh = args.source is not None or args.fetch
    if args.out and args.out.exists():
        p.error("output file exists")
    if args.verify:
        result = validate(read_json(args.verify))
        if fresh:
            ensure(digest(result) == digest(compute(args.source)), "source replay differs")
    else:
        if not fresh:
            p.error("writing results needs --source or --fetch")
        result = validate(compute(args.source))
        write_new(args.out, result)
    print(
        "Recomputed from three verified source files."
        if fresh
        else "Verified aggregate arithmetic only. Add --source DIR or --fetch for a full replay."
    )
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    options(p)
    args = p.parse_args(argv)
    try:
        result = run(p, args, verify, recompute)
        for arm in ("pooled", *policy.ARMS):
            v = result["summary"]["half"][arm]
            r = v["rounds"]["4"]
            m = v["strict"]
            print(
                f"{arm:<10} n={r['n']} context - memory {r['delta']:+.6f}   matched n={m['n']} borrowed - own {m['delta']:+.6f}   {m['groups']} simulated checks, expected gain {m['hits'] - m['uniform']:+.3f}"
            )
        print("Consistent across arms including pooled", result["tests"]["half"])
    except (ArithmeticError, OSError, TypeError, KeyError, ValueError, IndexError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
