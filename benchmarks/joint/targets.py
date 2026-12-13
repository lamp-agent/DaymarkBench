"""Compare prior-grade targeting with random encouragement under equal task budgets."""

import argparse
from collections import defaultdict
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import allocation, analysis, source

VERSION = "writing-offers-v1"
RESULTS = Path(__file__).with_name("targets.json")
GRID = {f"{m}:{g}": (m, g, "report") for m in (15, 20, 25) for g in (4, 5)}
CLOCKS = {s: (20, 5, s) for s in ("report", "page", "both")}
KEYS = ("L0", "L1", "H0", "H1")


def _hit(row, minutes, grade, clock):
    on_time = row["minutes"] <= minutes
    if clock == "page":
        on_time = row["page"] <= minutes
    elif clock == "both":
        on_time = on_time and row["page"] <= minutes
    return on_time and row["grade"] >= grade


def collect(rows):
    """One contribution per eligible person. No simulated outcomes enter the hit counts."""
    analysis.validate(rows)
    stats = {}
    for name, criteria in (("grid", GRID), ("clocks", CLOCKS)):
        groups = defaultdict(lambda: {k: [] for k in KEYS})
        required = ("minutes", "grade", "baseline") + (("page",) if name == "clocks" else ())
        available = 0
        for row in rows:
            if any(row[k] is None for k in required):
                continue
            available += 1
            key = ("L" if row["baseline"] < 4 else "H") + str(int(row["treated"]))
            groups[row["task"]][key].append(row)
        keep = {k: v for k, v in sorted(groups.items()) if all(v.values())}
        ensure(keep, "no task with both groups and arms")
        size = sum(len(records) for task in keep.values() for records in task.values())
        stats[name] = {
            "missing": len(rows) - available,
            "unsupported": available - size,
            "tests": {
                k: {
                    task: {
                        arm: [len(block), sum(_hit(row, *rule) for row in block)]
                        for arm, block in cell.items()
                    }
                    for task, cell in keep.items()
                }
                for k, rule in criteria.items()
            },
        }
    return {"participants": len(rows), **stats}


def summarize(stats):
    ensure(type(stats["participants"]) is int and stats["participants"] > 0, "bad cohort")
    output = {}
    for name, design in (("grid", GRID), ("clocks", CLOCKS)):
        block = stats[name]
        tests = block["tests"]
        ensure(set(tests) == set(design), "incomplete thresholds")
        output[name] = {key: allocation.score(cells) for key, cells in tests.items()}
        base = tests[next(iter(design))]
        for key, cells in tests.items():
            ensure(base.keys() == cells.keys(), "tasks changed across thresholds")
            for task, arms in cells.items():
                ensure(
                    all(v[0] == base[task][arm][0] for arm, v in arms.items()), "arm size changed"
                )
                for arm, (n, count) in arms.items():
                    if name == "grid":
                        m, g, _ = design[key]
                        for k, (limit, floor, _) in design.items():
                            if m <= limit and g >= floor:
                                ensure(count <= tests[k][task][arm][1], "threshold order")
                        if g == 4 and m > 15:
                            # Counts scoring in [4,5) cannot shrink as deadlines increase.
                            band = count - tests[f"{m}:5"][task][arm][1]
                            prior = (
                                tests[f"{m - 5}:4"][task][arm][1]
                                - tests[f"{m - 5}:5"][task][arm][1]
                            )
                            ensure(prior <= band, "inconsistent grade band")
                    else:
                        a, b = (tests[k][task][arm][1] for k in ("report", "page"))
                        ensure(
                            max(0, a + b - n) <= tests["both"][task][arm][1] <= min(a, b),
                            "incompatible times",
                        )
        ensure(
            all(type(block[k]) is int and block[k] >= 0 for k in ("missing", "unsupported")),
            "invalid exclusions",
        )
        retained = next(iter(output[name].values()))["n"]
        ensure(
            block["missing"] + block["unsupported"] + retained == stats["participants"],
            "unbalanced cohort",
        )
    grid = stats["grid"]["tests"]["20:5"]
    timed = stats["clocks"]["tests"]["report"]
    ensure(
        timed.keys() <= grid.keys() and stats["clocks"]["missing"] >= stats["grid"]["missing"],
        "invalid timing cohort",
    )
    for k, task in timed.items():
        for arm, (n, wins) in task.items():
            total, hits = grid[k][arm]
            ensure(wins <= hits and n - wins <= total - hits, "invalid time restriction")
    if stats["clocks"]["missing"] == stats["grid"]["missing"]:
        ensure(grid == timed, "identical cases differ")
    return output


def build(stats):
    data = {
        "protocol": VERSION,
        "source": "https://osf.io/xd7qw/",
        "files": source.HASHES,
        "counts": stats,
        "summary": summarize(stats),
    }
    return {**data, "sha256": digest(data)}


def verify(report):
    ensure(type(report) is dict, "expected a report")
    replay = build(report["counts"])
    ensure(digest(report) == digest(replay), "target arithmetic or digest differs")
    return replay


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    src = cli.add_mutually_exclusive_group()
    src.add_argument("--fetch", action="store_true", help="retrieve six public OSF files in memory")
    src.add_argument("--source", type=Path, help="directory with the six files")
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", nargs="?", type=Path, const=RESULTS)
    mode.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.out:
            ensure(args.fetch or args.source is not None, "use --source or --fetch")
            ensure(not args.out.exists(), "output exists")
        current = verify(read_json(args.verify)) if args.verify else None
        if args.fetch or args.source is not None:
            fresh = build(collect(source.load(args.source)))
            if args.out:
                write_new(args.out, fresh)
                current = fresh
            else:
                ensure(digest(fresh) == digest(current), "source recomputation differs")
            print("Recomputed from six OSF files.")
        else:
            print(
                "Verified from task-level counts. Use --source or --fetch for full recomputation."
            )
        v = current["summary"]["grid"]["20:5"]
        print(
            f"{v['invitations']} invitations among {v['n']} participants, {len(v['tasks'])} tasks."
        )
        print(
            f"Priority {v['priority']:.3%}, random {v['random']:.3%}, difference {100 * v['diff']:+.3f} pp."
        )
        print(
            f"Consistent direction {v['consistent']}, minimum changes to erase sign {v['flips']['minimum']}."
        )
    except (ValueError, OSError, KeyError, TypeError, ArithmeticError, IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
