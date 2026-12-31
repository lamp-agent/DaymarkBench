"""Check the review totals and bootstrap quantiles without any individual survey rows."""

from __future__ import annotations

import argparse
from collections import defaultdict

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json

from . import second_opinion as study

SCALE = 10**24
PUBLIC = "600172623c77582c9880a5139eb1b7f0c41dfc60e9910d8479d65d80a9ee142e"


def quantiles(frequencies):
    """Enclose the empirical bootstrap CDF by rounding only downwards.

    Each draw is one whole-person difference. At every sum, the stored
    integer divided by SCALE is a lower bound on its probability. All
    missing mass is available as a conservative upper error bound on
    *any* cumulative probability. Report a quantile only when the same
    position is certified for both ends of the enclosure.
    """
    pairs = list(frequencies)
    ensure(
        pairs
        and all(type(x) is int and type(k) is int and -4 <= x <= 4 and k > 0 for x, k in pairs),
        "invalid difference histogram",
    )
    ensure(len(dict(pairs)) == len(pairs), "duplicate difference")
    n = sum(count for _, count in pairs)
    ensure(0 < n <= 2058, "unexpected number of people")
    lower = {0: SCALE}
    for _ in range(n):
        accumulator = defaultdict(int)
        for position, weight in lower.items():
            for difference, count in pairs:
                accumulator[position + difference] += weight * count
        lower = {s: v // n for s, v in accumulator.items() if v >= n}
    missing = SCALE - sum(lower.values())
    ensure(0 <= missing <= SCALE // 10**12, "insufficient numerical precision")
    endpoints = []
    for threshold in (SCALE // 40, SCALE * 39 // 40):
        before = 0
        for k, value in sorted(lower.items()):
            if before + value >= threshold:
                ensure(before + missing < threshold, "ambiguous quantile")
                endpoints.append(k)
                break
            before += value
    ensure(len(endpoints) == 2, "missing quantile")
    return {
        "totals": endpoints,
        "per_person": [round(x / n, 9) for x in endpoints],
        "mass_error_numerator": missing,
        "denominator": SCALE,
    }


def check(report):
    ensure(
        report["protocol"] == study.VERSION and report["plan_sha256"] == study.PLAN_HASH,
        "different review protocol",
    )
    primary = report["submissions"]["a"]["primary"]
    frequencies = primary["difference_counts"]
    n = primary["people"]
    count = sum(k for _, k in frequencies)
    total = sum(x * k for x, k in frequencies)
    ensure(
        n == count == 2058
        and total == primary["extra_found"]
        and primary["per_person"] == round(total / n, 9)
        and primary["wins"] == sum(k for x, k in frequencies if x > 0)
        and primary["ties"] == sum(k for x, k in frequencies if x == 0)
        and primary["losses"] == sum(k for x, k in frequencies if x < 0)
        and primary["criterion_met"] == (primary["interval95"][0] > 0),
        "disagreement with whole-person counts",
    )
    for key, correct in (("a", 63048), ("r", 63234)):
        arm = report["submissions"][key]
        errors = arm["errors_before"]
        ensure(
            arm["correct"] == correct and errors + correct == arm["answers"] == n * 40,
            "different outcomes",
        )
        switches = arm["switches"]
        gain = switches["new_only"] - switches["old_only"]
        ensure(
            gain == sum(arm["support_minus_self_by_fold"]) == sum(arm["support_minus_self_by_half"])
            and (key != "a" or gain == total),
            "disagreement across splits",
        )
        for budget, row in zip(study.BUDGETS, arm["budgets"], strict=True):
            reviews = budget * 2 * n
            ensure(
                row["per_half"] == budget
                and row["reviews"] == reviews
                and row["uniform_found"] == errors * budget / 20,
                "different budget",
            )
            selectors = row["selectors"]
            ensure(set(selectors) == set(study.METHODS), "different selectors")
            for metric in selectors.values():
                ensure(
                    0 <= metric["found"] <= reviews
                    and 0 <= metric["left"] <= n * 40 - reviews
                    and metric["found"] + metric["left"] == errors
                    and 0 <= metric["boundary_ties"] <= 2 * n,
                    "impossible review totals",
                )
            if budget == 2:
                shared = selectors["self"]["found"] - switches["old_only"]
                ensure(
                    shared == selectors["support"]["found"] - switches["new_only"]
                    and 0 <= shared <= reviews - switches["changed"]
                    and 0 <= switches["new_only"] <= switches["changed"]
                    and 0 <= switches["old_only"] <= switches["changed"],
                    "different switched items",
                )
    sizes = [len(range(i, n, 5)) for i in range(5)]
    donors = report["submissions"]["a"]["other_history"]
    ensure(
        donors["menu_donor_pairs"] == 2 * sum(m * (m - 1) for m in sizes)
        and 0 <= donors["expected_found"] <= 4 * n,
        "wrong donor comparison",
    )
    ensure(
        report["sha256"] == PUBLIC == digest({k: v for k, v in report.items() if k != "sha256"}),
        "different aggregate",
    )
    return quantiles(frequencies)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args(argv)
    try:
        verified = check(read_json(study.RESULT))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        cli.error(str(exc))
    print("Verified the published aggregate counts.")
    print("Empirical bootstrap interval, all resamples", verified["per_person"])
    print(
        "Bound on lost probability mass",
        verified["mass_error_numerator"],
        "/",
        verified["denominator"],
    )
    print(
        "This checks uncertainty given the histogram. Rebuilding the predictions requires survey data."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
