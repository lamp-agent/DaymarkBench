"""Post-hoc checks for expected budgets, prior ambiguity and a fixed public policy."""

import itertools
from argparse import ArgumentParser
from fractions import Fraction
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new
from examples.digest import choose

from . import budget
from .engine import CAPS, CONDITIONS
from .solve import solve
from .study import evaluate, summarize

RESULTS = Path(__file__).with_name("sensitivity.json")


def upper_hull(curve):
    """Upper envelope of success with one expected-cost constraint."""
    hull = []
    for b, row in sorted(curve.items(), key=lambda item: int(item[0])):
        x, y = int(b), row["success"]
        ensure(row["contacts"] == x, "not a breakpoint")
        while len(hull) >= 2:
            (x0, y0), (x1, y1) = hull[-2:]
            if (y1 - y0) * (x - x1) > (y - y1) * (x1 - x0):
                break
            hull.pop()
        hull.append([x, y])
    return hull


def value(hull, b):
    """Above the last point it is optimal to leave some contacts unused."""
    if not hull or b < hull[0][0]:
        return None
    for (x0, y0), (x1, y1) in itertools.pairwise(hull):
        if b <= x1:
            return y0 + Fraction((b - x0) * (y1 - y0), x1 - x0)
    return Fraction(hull[-1][1])


def stressed(v):
    """Total successes out of 48 under skip-, once-, and shift-heavy priors."""
    return [sum(v[1:]) + 3 * x for x in v[1:]]


def robustness(vectors):
    # Minimum across three priors cannot beat the average of just the last
    # two. This inequality also holds for mixtures of deterministic policies.
    def bound(v):
        _, once, shift = stressed(v)
        return Fraction(once + shift, 2)

    upper = max(map(bound, vectors))
    pure = max(vectors, key=lambda v: (min(stressed(v)), sum(v[1:]), -v[0]))
    # Find a matching primal witness by mixing opposite tie breaks equally.
    # This shortcut checks a certificate for our panels, not a general LP.
    support = [v for v in vectors if bound(v) == upper]
    opposite = {tuple(v): v for v in support}
    for a in support:
        b = opposite.get((a[0], a[1], a[3], a[2]))
        if b is None:
            continue
        means = [Fraction(x + y, 2) for x, y in zip(stressed(a), stressed(b))]
        if min(means) == upper:
            return {
                "pure": pure,
                "pure_scores": stressed(pure),
                "mixture": [a, b],
                "mixture_scores": [str(x) for x in means],
                "upper_bound": str(upper),
            }
    raise ValueError("no tight two-prior certificate")


def analyze(panel):
    cap = panel["cap"]
    hulls = {k: upper_hull(panel["curves"][k]) for k in ("any", "wait", "early")}
    grid = []
    for b in range(24 * cap + 1):
        values = {k: value(h, b) for k, h in hulls.items()}
        grid.append({k: None if v is None else str(v) for k, v in values.items()})
    return {
        "cap": cap,
        "envelopes": hulls,
        "expected_by_budget": grid,
        "unknown_prior": robustness(panel["pareto_vectors"]),
    }


def transfer():
    rows = {}
    for mode in CONDITIONS:
        curve = []
        for cap in CAPS:
            result = summarize(evaluate(choose, cap, mode))
            best = solve(cap, mode)
            ensure(result["oversteps"] == result["invalid"] == 0, "policy violated constraints")
            curve.append(
                {
                    "success": result["success"],
                    "contacts": result["contacts"],
                    "by_intent": result["by_intent"],
                    "missed_successes": best.hits - result["success"],
                    "excess_at_equal_success": result["contacts"] - best.contacts
                    if result["success"] == best.hits
                    else None,
                }
            )
        rows[mode] = curve
    return rows


def study():
    # Recompute both vector frontiers and every executable witness.
    data = budget.study()
    return {
        "protocol": "digest-sensitivity-v1",
        "panels": [analyze(p) for p in data["panels"]],
        "example": transfer(),
    }


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=RESULTS, metavar="FILE")
    mode.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        data = study()
        if args.verify:
            ensure(digest(data) == digest(read_json(args.verify)), "sensitivity results differ")
            print("Verified expected-cost envelopes, prior certificates and policy transfer.")
        else:
            write_new(args.out, data)
        for panel in data["panels"]:
            print(
                "Path cap",
                panel["cap"],
                "best worst-prior expected hits out of 48",
                panel["unknown_prior"]["upper_bound"],
            )
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
