"""Export pairs of Journey results at the opening level, recomputing uncertainty."""

from __future__ import annotations

import csv
from io import StringIO
from random import Random
from statistics import quantiles

from benchmarks.board.research import calendar_counts
from benchmarks.journey import order, robustness
from daymark.live.catalog import ensure

COUNTS = ("met", "passed", "resolved", "errors_left", "contacts")


def interval(values):
    """Inclusive percentiles over resampled whole openings, as in the paper."""
    if len(set(values)) < 2:
        return None
    rng = Random(2718)
    size = len(values)
    means = [sum(rng.choices(values, k=size)) / size for _ in range(4000)]
    bounds = quantiles(means, n=40, method="inclusive")
    lo, hi = round(bounds[0], 6), round(bounds[-1], 6)
    return [lo, hi] if lo != hi else None


def _pair(source, fields, limit, sequence, needs):
    result = {
        "weekly_limit": limit,
        "service_order": sequence,
        "seed": source["seed"],
        "opportunities": 4 * needs,
    }
    for arm in order.AGENTS:
        values = dict(zip(fields, source[arm], strict=True))
        for name in COUNTS:
            value = values[name]
            ensure(type(value) is int and value >= 0, "invalid opening count")
            result[f"{arm}_{name}"] = value
    return result


def budgets(reference):
    ensure(
        reference["seeds"] == list(robustness.SEEDS)
        and reference["run_columns"] == list(robustness.COLUMNS)
        and reference["resampling"] == {"unit": "opening", "draws": 4000, "seed": 2718}
        and reference["contrast"] == "reserve_minus_shared"
        and reference["primary_weekly_limit"] == 4
        and [p["weekly_limit"] for p in reference["panels"]] == list(robustness.LIMITS),
        "different budget comparison",
    )
    pairs = {}
    needs = {}
    for panel in reference["panels"]:
        limit = panel["weekly_limit"]
        raw = panel["openings"]
        ensure([r["seed"] for r in raw] == reference["seeds"], "different budget openings")
        rows = []
        for item in raw:
            seed, count = item["seed"], item["needs"]
            ensure(
                type(count) is int and count >= 0 and needs.setdefault(seed, count) == count,
                "different underlying needs",
            )
            row = _pair(item, reference["run_columns"], limit, order.REFERENCE, count)
            pairs[limit, order.REFERENCE, seed] = row
            rows.append(row)
        totals = {
            "met": 12 * len(rows),
            "passed": 120 * len(rows),
            "resolved": sum(r["opportunities"] for r in rows),
            "errors_left": 128 * len(rows),
        }
        for name, n in totals.items():
            result = panel["outcomes"][name]
            changes = [r[f"reserve_{name}"] - r[f"shared_{name}"] for r in rows]
            ensure(
                result["denominator"] == n
                and all(sum(r[f"{a}_{name}"] for r in rows) == result[a] for a in order.AGENTS)
                and result["delta"] == sum(changes)
                and result["mean_per_opening"] == round(sum(changes) / len(rows), 6)
                and result["openings"] == robustness._wins(changes, name)
                and result["ci95"] == interval(changes),
                f"weekly limit {limit}, {name}: opening counts or interval differ",
            )
        for agent in order.AGENTS:
            ensure(
                sum(r[agent + "_contacts"] for r in rows) == panel["operations"][agent]["contacts"],
                "different contact totals",
            )
    return pairs


def export(reference, calendar):
    """The 4-contact PLAT comparison is present in both studies. Keep it once."""
    calendar_counts(calendar, reference)
    pairs = budgets(reference)
    for code, schedule in calendar["schedules"].items():
        for item in schedule["records"]:
            seed = item["seed"]
            base = pairs[4, order.REFERENCE, seed]
            row = _pair(item, calendar["columns"], 4, code, base["opportunities"] // 4)
            ensure(pairs.setdefault((4, code, seed), row) == row, "different reference opening")
    ensure(len(pairs) == 28 * 64, "incomplete paired rows")
    data = StringIO(newline="")
    writer = csv.DictWriter(data, fieldnames=list(next(iter(pairs.values()))), lineterminator="\n")
    writer.writeheader()
    writer.writerows(pairs[k] for k in sorted(pairs))
    return data.getvalue().encode("utf-8")
