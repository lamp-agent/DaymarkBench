"""Evaluate the fixed design from PLAN.md, including both directions of the split."""

import argparse
from collections import Counter, defaultdict
from itertools import combinations, product
from math import isfinite
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import read_json, write_new

from .analysis import _jackknife, _round

MODELS = ("additive", "specific", "earlier_response")
TOLERANCE = 1e-9
PLAN = "60faad3"
RESULT = Path(__file__).with_name("orientation.json")


def _arrange(rows, scores):
    """Join held-out scores by both keys before introducing outcomes."""
    ensure(rows and len(rows) == len(scores), "unmatched forecast count")
    halves, folds = {}, {}
    by_half = defaultdict(lambda: defaultdict(dict))
    for r, s in zip(rows, scores, strict=True):
        who, item, price = r["person"], r["product"], r["cents"]
        ensure((who, item) == (s["person"], s["product"]), "forecast alignment mismatch")
        ensure(all(type(v) is int for v in (who, item, price)) and price >= 0, "invalid key")
        ensure(all(type(r[k]) is int and r[k] in (0, 1) for k in ("earlier", "later")), "labels")
        fold, half = s["fold"], s["half"]
        ensure(type(half) is int and half in (0, 1), "bad product half")
        ensure(type(fold) is int and fold in range(5), "bad fold")
        ensure(folds.setdefault(who, fold) == fold, "person in multiple folds")
        ensure(halves.setdefault(item, half) == half, "product in multiple halves")
        column = by_half[half][item]
        ensure(who not in column, "duplicate forecast")
        values = (s["additive"], s["specific"], r["earlier"])
        ensure(all(isfinite(v) for v in values), "nonfinite forecast")
        column[who] = (fold, price, r["later"], values)
    ensure(set(by_half) == {0, 1} and len(rows) == len(halves) * len(folds), "incomplete panel")
    return by_half, sorted(folds)


def _rectangles(columns, people):
    """Emit each price- and fold-matched crossing once with signs fixed by the labels."""
    for x, y in combinations(sorted(columns), 2):
        groups = defaultdict(lambda: ([], []))
        for who in people:
            fold, a, first, sx = columns[x][who]
            _, b, second, sy = columns[y][who]
            if first != second:
                groups[fold, a, b][first].append((who, sx, sy))
        for left_no, left_yes in groups.values():
            yield from product(left_yes, left_no)


def _evaluate(columns, people):
    counts = {name: Counter() for name in MODELS}
    for column in columns.values():
        for _, _, label, values in column.values():
            for name, value in zip(MODELS, values, strict=True):
                counts[name]["row_correct"] += (value >= 0.5) == label
    exposure = Counter()
    credit = {name: Counter() for name in MODELS}
    for (a, ax, ay), (b, bx, by) in _rectangles(columns, people):
        exposure[a] += 1
        exposure[b] += 1
        for j, name in enumerate(MODELS):
            contrast = (ax[j] - ay[j]) - (bx[j] - by[j])
            point = 1 if contrast > TOLERANCE else 0 if contrast < -TOLERANCE else 0.5
            stats = counts[name]
            stats[{1: "wins", 0: "losses", 0.5: "ties"}[point]] += 1
            correct = ax[j] >= 0.5, ay[j] < 0.5, bx[j] < 0.5, by[j] >= 0.5
            stats["all_correct"] += all(correct)
            stats["all_reversed"] += not any(correct)
            credit[name][a] += point
            credit[name][b] += point
    ensure(counts["additive"]["wins"] == counts["additive"]["losses"] == 0, "offset drift")
    return counts, exposure, credit


def _summary(columns, people, counts, exposure, credit):
    n = sum(exposure.values()) // 2
    rows = columns * len(people)
    result = {"rows": rows, "rectangles": n, "represented": len(exposure), "forecasts": {}}
    for name in MODELS:
        c = counts[name]
        hit = c["wins"] + c["ties"] / 2
        ensure(c["wins"] + c["ties"] + c["losses"] == n, "missing comparisons")
        ensure(sum(credit[name].values()) == 2 * hit, "lost respondent contribution")
        estimates = [
            (hit - credit[name][i]) / (n - exposure[i]) if n > exposure[i] else None for i in people
        ]
        result["forecasts"][name] = {
            "orientation": _jackknife(hit / n if n else None, estimates),
            "wins": c["wins"],
            "ties": c["ties"],
            "losses": c["losses"],
            "row_correct": c["row_correct"],
            "accuracy": c["row_correct"] / rows,
            "all_correct": c["all_correct"],
            "all_reversed": c["all_reversed"],
        }
    return result


def evaluate(rows, forecasts):
    halves, people = _arrange(rows, forecasts)
    per_half = {}
    counts = {name: Counter() for name in MODELS}
    exposure = Counter()
    credit = {name: Counter() for name in MODELS}
    for half in (0, 1):
        stats, exposed, points = _evaluate(halves[half], people)
        per_half[str(half)] = _summary(len(halves[half]), people, stats, exposed, points)
        exposure.update(exposed)
        for name in MODELS:
            counts[name].update(stats[name])
            credit[name].update(points[name])
    overall = _summary(sum(map(len, halves.values())), people, counts, exposure, credit)
    interval = overall["forecasts"]["specific"]["orientation"]["ci95"]
    directions = [r["forecasts"]["specific"]["orientation"]["estimate"] for r in per_half.values()]
    positive = bool(
        interval and interval[0] > 0.5 and all(v is not None and v >= 0.5 for v in directions)
    )
    return _round(
        {
            "plan_commit": PLAN,
            "people": len(people),
            "tolerance": TOLERANCE,
            "overall": overall,
            "target_half": per_half,
            "positive_by_plan": positive,
        }
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--verify", action="store_true")
    args = parser.parse_args(argv)
    from .orientation_model import predictions
    from .source import load

    rows = load(args.cache)
    # The model receives no outcome column, published forecasts or question text.
    inputs = [{k: r[k] for k in ("person", "product", "cents", "earlier")} for r in rows]
    result = evaluate(rows, predictions(inputs))
    if args.verify:
        ensure(result == read_json(RESULT), "orientation results differ from archive")
        print("Verified the pre-specified orientation analysis.")
    else:
        write_new(args.out, result)


if __name__ == "__main__":
    main()
