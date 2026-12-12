"""Matched-offer reversals between two people on two products."""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from math import fsum, sqrt

REFERENCE = "earlier_response"


def _columns(rows):
    """Order products and respondents once so every column uses the same people."""
    if not rows:
        raise ValueError("empty study")
    predictors = set(rows[0]["predictions"])
    if REFERENCE in predictors:
        raise ValueError("reserved predictor name")
    people = set()
    products = defaultdict(dict)
    for r in rows:
        if any(type(r[k]) is not int for k in ("person", "product", "cents")) or r["cents"] < 0:
            raise ValueError("invalid person, product or cents")
        values = (r["earlier"], r["later"], *r["predictions"].values())
        if set(r["predictions"]) != predictors or any(
            type(v) is not int or v not in (0, 1) for v in values
        ):
            raise ValueError("expected complete binary responses and common predictors")
        person = r["person"]
        column = products[r["product"]]
        if person in column:
            raise ValueError("duplicate person and product")
        people.add(person)
        column[person] = r
    if len(rows) != len(people) * len(products):
        raise ValueError("incomplete person by product panel")
    ordered = sorted(people)
    columns = [[products[p][i] for i in ordered] for p in sorted(products)]
    return columns, [REFERENCE, *sorted(predictors)]


def _groups(a, b):
    """Within two products, exact price pairs partition the two opposing groups."""
    groups = defaultdict(lambda: ([], []))
    for i, (x, y) in enumerate(zip(a, b, strict=True)):
        if x["later"] != y["later"]:
            groups[x["cents"], y["cents"]][x["later"]].append(i)
    for left, right in groups.values():
        if left and right:
            yield left, right


def _credit(losses, left, right):
    """A person's deletion removes every rectangle with an opposite-side partner."""
    for i in left:
        losses[i] += len(right)
    for i in right:
        losses[i] += len(left)


def _forecast_group(a, b, left, right, name, correct, reversed_):
    # Within each side, retain only predictions that switch across the two products.
    # An observed crossing admits exactly two predicted crossing orientations.
    same, opposite = ([], []), ([], [])
    for side, members in enumerate((left, right)):
        for i in members:
            x, y = a[i], b[i]
            if name == REFERENCE:
                first, second = x["earlier"], y["earlier"]
            else:
                first, second = x["predictions"][name], y["predictions"][name]
            if first != second:
                (same if first == side else opposite)[side].append(i)
    _credit(correct, *same)
    _credit(reversed_, *opposite)


def _rate(numerator, denominator, removed, exposure):
    """Delete one full respondent at a time, keeping all other forecasts fixed."""
    result = {"estimate": None, "se": None, "ci95": None}
    if not denominator:
        return result
    point = numerator / denominator
    result["estimate"] = round(point, 9)
    n = len(exposure)
    if n < 2 or max(exposure) == denominator:
        return result
    leave_one = [
        (numerator - x) / (denominator - y) for x, y in zip(removed, exposure, strict=True)
    ]
    mean = fsum(leave_one) / n
    se = sqrt((n - 1) / n * fsum((v - mean) ** 2 for v in leave_one))
    result["se"] = round(se, 9)
    if min(leave_one) != max(leave_one):
        result["ci95"] = [round(point + sign * 1.96 * se, 9) for sign in (-1, 1)]
    return result


def _summarize(correct, reversed_, exposure, total):
    # Each rectangle was credited to both participants.
    hits = sum(correct) // 2
    flips = sum(reversed_) // 2
    any_crossing = [a + b for a, b in zip(correct, reversed_, strict=True)]
    net = [a - b for a, b in zip(correct, reversed_, strict=True)]
    return {
        "all_correct": hits,
        "all_reversed": flips,
        "predicted_crossings": hits + flips,
        "scores": {
            "all_correct": _rate(hits, total, correct, exposure),
            "all_reversed": _rate(flips, total, reversed_, exposure),
            "predicted_crossings": _rate(hits + flips, total, any_crossing, exposure),
            "net": _rate(hits - flips, total, net, exposure),
        },
    }


def analyze(rows: list[dict]) -> dict:
    """Count unordered reversals in a complete panel. Emit aggregates only."""
    columns, names = _columns(rows)
    people = len(columns[0])
    exposure = [0] * people
    losses = {name: ([0] * people, [0] * people) for name in names}
    # One bit per partner avoids retaining a potentially large set of dyad tuples.
    partners = [0] * people
    product_pairs = offer_pairs = 0
    for a, b in combinations(columns, 2):
        represented = False
        for left, right in _groups(a, b):
            represented = True
            offer_pairs += 1
            _credit(exposure, left, right)
            for side, other in ((left, right), (right, left)):
                mask = sum(1 << i for i in other)
                for i in side:
                    partners[i] |= mask
            for name, (correct, reversed_) in losses.items():
                _forecast_group(a, b, left, right, name, correct, reversed_)
        product_pairs += represented
    total = sum(exposure) // 2
    return {
        "version": "1.0.0",
        "coverage": {
            "input_rows": len(rows),
            "input_people": people,
            "products": len(columns),
            "rectangles": total,
            "people": sum(n > 0 for n in exposure),
            "person_pairs": sum(mask.bit_count() for mask in partners) // 2,
            "product_pairs": product_pairs,
            "offer_pairs": offer_pairs,
        },
        "forecasts": {
            name: _summarize(*values, exposure, total) for name, values in losses.items()
        },
    }
