"""Post-hoc display-order sensitivity of the fixed-budget review experiment."""

from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
from itertools import permutations
from math import factorial
from pathlib import Path
from random import Random

from daymark.journey.signals import ORDERS, SCALE
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new
from daymark.twin import catalog as quotes

from . import review

ROOT = review.ROOT
REPORT = ROOT / "ties.json"
SOURCE_HASH = "42d001bca4afe9bc8854bd943a179310dc8490d4238ec9db324d57bea837460e"


def _candidates(scores):
    """Positions with the same smallest absolute distance from one half."""
    distance = [abs(2 * x - SCALE) for x in scores]
    nearest = min(distance)
    return tuple(i for i, v in enumerate(distance) if v == nearest)


def _bounds(old, new, wrong):
    """Range at a single review under all shared priority orders of that menu.

    To make i win the old tie and j win the new tie, put i then j first
    if i is outside the new set, or j then i if j is outside the old set.
    Distinct winners both in the intersection would need to precede each other.
    """
    gains = [
        wrong[j] - wrong[i] for i in old for j in new if i == j or i not in new or j not in old
    ]
    return min(gains), max(gains)


def _distribution(groups, size):
    """Exact counts over every common permutation of the display positions.

    For one set of tied items, only its first displayed member can be chosen.
    Group the signed error indicators by tied set before enumerating orders.
    """
    values = [
        (frozenset(options), payoffs)
        for options, payoffs in groups.items()
        if any(payoffs.values())
    ]

    def apply(order):
        result = 0
        for options, payoffs in values:
            for j in order:
                if j in options:
                    result += payoffs[j]
                    break
        return result

    ordinary = tuple(range(size))
    counts = Counter(apply(order) for order in permutations(ordinary))
    n = sum(counts.values())
    total = sum(value * count for value, count in counts.items())
    expected = sum(
        (Fraction(sum(payoffs.values()), len(options)) for options, payoffs in values), Fraction()
    )
    ensure(n == factorial(size) and Fraction(total, n) == expected, "permutation recount differs")
    return {
        "orders": n,
        "original": apply(ordinary),
        "reversed": apply(ordinary[::-1]),
        "smallest": min(counts),
        "largest": max(counts),
        "ahead": sum(count for v, count in counts.items() if v > 0),
        "tied": counts.get(0, 0),
        "behind": sum(count for v, count in counts.items() if v < 0),
        "mean_numerator": expected.numerator,
        "mean_denominator": expected.denominator,
        "mean": round(float(expected), 9),
        "histogram": [[v, counts[v]] for v in sorted(counts)],
    }


def _bootstrap(exact):
    n = len(exact)
    # 8! is a common denominator for uniform choices among 1 to 8 tied quotes.
    scale = factorial(quotes.SIZE)
    ensure(all(scale % k.denominator == 0 for k in exact), "unknown menu width")
    samples = [int(k * scale) for k in exact]
    rng = Random(12381)
    means = sorted(sum(rng.choices(samples, k=n)) / (scale * n) for _ in range(4000))
    return [round(means[99], 9), round(means[3899], 9)]


def study(archive):
    ensure(
        archive["protocol"] == review.PROTOCOL
        and archive["panel"] == "registered"
        and archive["plan_sha256"] == review.PLAN_HASH
        and archive["fit_sha256"] == review.FIT_HASH
        and archive["sha256"] == SOURCE_HASH
        and archive["sha256"] == digest({k: v for k, v in archive.items() if k != "sha256"})
        and [r["seed"] for r in archive["openings"]] == review.SEEDS["registered"],
        "use the registered forecast-review comparison",
    )
    ensure(
        archive["summary"] == review.aggregate(archive["openings"]),
        "source counts differ",
    )
    sizes = {arm: Counter() for arm in ("P", "I")}
    signed_errors = {arm: {} for arm in sizes}
    totals = {arm: [] for arm in sizes}
    bounds = {arm: Counter() for arm in sizes}
    equal = 0
    switched = 0
    calls = 0
    for row in archive["openings"]:
        expected = dict.fromkeys(sizes, Fraction())
        for key in review.PRIORITIES:
            batches = row["paths"][key]["batches"]
            ensure([b["day"] for b in batches] == list(ORDERS), "wrong calendar")
            for batch in batches:
                picks = batch["review"]
                scores = batch["scores"]
                outcomes = batch["choices"]
                ensure(
                    all(len(scores[k]) == quotes.SIZE for k in sizes)
                    and len(outcomes) == quotes.SIZE
                    and all(picks[k] == review._pick(scores[k], batch["remaining"]) for k in sizes),
                    "wrong menu or review",
                )
                if picks["P"] is None:
                    continue
                calls += 1
                menus = {a: _candidates(scores[a]) for a in sizes}
                equal += menus["P"] == menus["I"]
                switched += picks["P"] != picks["I"]
                for forecast, ranges in bounds.items():
                    wrong = [
                        int((score * 2 >= SCALE) != answer)
                        for score, answer in zip(scores[forecast], outcomes, strict=True)
                    ]
                    ranges[_bounds(menus["P"], menus["I"], wrong)] += 1
                for selector, options in menus.items():
                    sizes[selector][len(options)] += 1
                    sign = 1 if selector == "I" else -1
                    for forecast, group in signed_errors.items():
                        errors = group.setdefault(options, Counter())
                        for j in options:
                            wrong = (scores[forecast][j] * 2 >= SCALE) != outcomes[j]
                            errors[j] += sign * int(wrong)
                            expected[forecast] += Fraction(sign * int(wrong), len(options))
        for arm, values in totals.items():
            values.append(expected[arm])
    summary = archive["summary"]
    ensure(switched == summary["switches"]["changed"], "different selected positions")
    effects = {}
    for arm, value in totals.items():
        by_order = _distribution(signed_errors[arm], quotes.SIZE)
        ordinary = (
            summary["cells"][arm + "P"]["errors_left"] - summary["cells"][arm + "I"]["errors_left"]
        )
        limits = bounds[arm]
        low = sum(a * count for (a, _), count in limits.items())
        high = sum(b * count for (_, b), count in limits.items())
        ensure(
            by_order["original"] == ordinary
            and calls == summary["cells"][arm + "P"]["reviews"]
            and low <= by_order["smallest"] <= by_order["largest"] <= high
            and sum(value) == Fraction(by_order["mean_numerator"], by_order["mean_denominator"]),
            "ordinary or uniform policy recount differs",
        )
        effects[arm] = {
            "common_permutations": by_order,
            "separate_order_per_menu": {
                "smallest": low,
                "largest": high,
                "bounds_counts": [[a, b, n] for (a, b), n in sorted(limits.items())],
            },
            "uniform_per_opening": round(float(sum(value) / len(value)), 9),
            "uniform_ci95": _bootstrap(value),
        }
    body = {
        "protocol": "journey-signals-display-1",
        "source_sha256": archive["sha256"],
        "reviewed": calls,
        "same_tied_set": equal,
        "same_position": calls - switched,
        "tie_sizes": {k: [[d, v] for d, v in sorted(s.items())] for k, s in sizes.items()},
        "selector_gains": effects,
    }
    return {**body, "sha256": digest(body)}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--verify", type=Path, nargs="?", const=REPORT)
    args = cli.parse_args(argv)
    try:
        results = study(read_json(review.RESULT))
        if args.out:
            write_new(args.out, results)
        else:
            ensure(digest(read_json(args.verify)) == digest(results), "different display audit")
    except (OSError, KeyError, IndexError, TypeError, ValueError) as e:
        cli.error(str(e))
    print(results["sha256"])
    for label, cell in results["selector_gains"].items():
        stats = cell["common_permutations"]
        print(label, {k: v for k, v in stats.items() if k != "histogram"}, cell["uniform_ci95"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
