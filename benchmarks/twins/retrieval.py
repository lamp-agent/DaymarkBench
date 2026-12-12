"""Score frozen, budgeted retrieval policies against hidden target choices."""

import argparse
from collections import Counter
from math import isfinite
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from .analysis import _jackknife, _round
from .memory import fold_map
from .orientation import TOLERANCE, _rectangles
from .orientation_model import _halves, _panel

PLAN = "db6dc02"
CONDITIONS = ("fixed", "ranked", "adaptive")
BUDGETS = (0, 1, 2, 4, 8)
RESULT = Path(__file__).with_name("retrieval.json")


def _design(rows):
    """Construct the same two half samples for every policy before scoring."""
    halves = _halves(_panel(rows))
    folds = fold_map(rows)
    people = sorted(folds)
    groups = [{item: {} for item in half} for half in halves]
    indexes = [[], []]
    for i, row in enumerate(rows):
        person, item, later = row["person"], row["product"], row["later"]
        ensure(type(later) is int and later in (0, 1), "bad target")
        half = int(item in groups[1])
        indexes[half].append(i)
        groups[half][item][person] = folds[person], row["cents"], later, i
    index = {p: i for i, p in enumerate(people)}
    rectangles = [
        [
            (index[a], index[b], ax, ay, bx, by)
            for (a, ax, ay), (b, bx, by) in _rectangles(columns, people)
        ]
        for columns in groups
    ]
    ensure(all(rectangles), "need reversals in each product half")
    exposed = Counter(p for part in rectangles for row in part for p in row[:2])
    n = sum(map(len, rectangles))
    ensure(max(exposed.values()) < n, "need multiple participants for deletion")
    return {
        "eligible": {(p, h): set(halves[1 - h]) for p in people for h in (0, 1)},
        "labels": [r["later"] for r in rows],
        "indexes": indexes,
        "rectangles": rectangles,
        "exposed": [exposed[i] for i in range(len(people))],
        "total": n,
    }


def _score(design, scores):
    labels = design["labels"]
    ensure(len(scores) == len(labels) and all(map(isfinite, scores)), "bad scores")
    points = [0.0] * len(design["exposed"])
    by_half = []
    correct = 0
    full = 0
    for indexes, part in zip(design["indexes"], design["rectangles"], strict=True):
        row_hits = sum((scores[i] >= 0.5) == labels[i] for i in indexes)
        correct += row_hits
        wins = ties = 0
        for a, b, ax, ay, bx, by in part:
            diff = (scores[ax] - scores[ay]) - (scores[bx] - scores[by])
            win = diff > TOLERANCE
            tie = abs(diff) <= TOLERANCE
            wins += win
            ties += tie
            points[a] += win + 0.5 * tie
            points[b] += win + 0.5 * tie
        full += wins + 0.5 * ties
        by_half.append(
            {
                "wins": wins,
                "ties": ties,
                "losses": len(part) - wins - ties,
                "orientation": (wins + 0.5 * ties) / len(part),
                "row_correct": row_hits,
                "accuracy": row_hits / len(indexes),
            }
        )
    ensure(sum(points) == 2 * full, "deletion count mismatch")
    n = design["total"]
    reps = [(full - p) / (n - d) for p, d in zip(points, design["exposed"], strict=True)]
    return {
        "row_correct": correct,
        "accuracy": correct / len(scores),
        "orientation": _jackknife(full / n, reps),
        "target_half": by_half,
    }, reps


def evaluate(rows, trials):
    design = _design(rows)
    by_strategy = {name: {} for name in CONDITIONS}
    paths, replicates, first = {}, {}, {}
    for name, k, scores, selected in trials:
        ensure(name in CONDITIONS and k in BUDGETS and (name, k) not in paths, "unexpected trial")
        ensure(selected.keys() == design["eligible"].keys(), "missing retrieval paths")
        for key, path in selected.items():
            ensure(len(path) == len(set(path)) == k, "budget or duplicate query")
            ensure(set(path) <= design["eligible"][key], "out-of-context product")
        paths[name, k] = {key: tuple(p) for key, p in selected.items()}
        if k == 0 or (k == 1 and name != "fixed"):
            fingerprint = digest(scores)
            ensure(first.setdefault(k, fingerprint) == fingerprint, "identical inputs diverged")
        data, reps = _score(design, scores)
        by_strategy[name][str(k)] = data
        replicates[name, k] = reps

    ensure(len(paths) == len(CONDITIONS) * len(BUDGETS), "missing retrieval conditions")
    for name in CONDITIONS:
        for key, path in paths[name, max(BUDGETS)].items():
            ensure(all(path[:k] == paths[name, k][key] for k in BUDGETS), "non-nested retrieval")
    comparisons = {}
    for k in BUDGETS:
        a, b = (by_strategy[name][str(k)] for name in ("adaptive", "ranked"))
        delta = a["orientation"]["estimate"] - b["orientation"]["estimate"]
        reps = [
            x - y for x, y in zip(replicates["adaptive", k], replicates["ranked", k], strict=True)
        ]
        different = sum(
            path != paths["ranked", k][key] for key, path in paths["adaptive", k].items()
        )
        ensure(k > 1 or different == 0, "adaptive changed the first lookup")
        comparisons[str(k)] = {
            "different_paths": different,
            "different_sets": sum(
                set(path) != set(paths["ranked", k][key])
                for key, path in paths["adaptive", k].items()
            ),
            "orientation": _jackknife(delta, reps),
            "accuracy": a["accuracy"] - b["accuracy"],
            "orientation_by_half": [
                x["orientation"] - y["orientation"]
                for x, y in zip(a["target_half"], b["target_half"], strict=True)
            ],
        }
    primary = comparisons["4"]
    low = primary["orientation"]["ci95"][0]
    return _round(
        {
            "plan_commit": PLAN,
            "budgets": list(BUDGETS),
            "people": len(design["exposed"]),
            "episodes_per_strategy": len(design["eligible"]),
            "rows": len(rows),
            "rectangles": design["total"],
            "strategies": by_strategy,
            "adaptive_minus_ranked": comparisons,
            "adaptive_advantage_at_four": low > 0 and min(primary["orientation_by_half"]) >= 0,
        }
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, required=True)
    destination = cli.add_mutually_exclusive_group(required=True)
    destination.add_argument("--verify", action="store_true")
    destination.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    from .retrieval_model import forecasts
    from .source import load

    rows = load(args.cache)
    visible = [{k: r[k] for k in ("person", "product", "cents", "earlier")} for r in rows]
    result = evaluate(rows, forecasts(visible))
    if args.verify:
        ensure(result == read_json(RESULT), "retrieval study differs")
        print("Verified selected history paths, scores and the paired retrieval comparison.")
    else:
        write_new(args.out, result)


if __name__ == "__main__":
    main()
