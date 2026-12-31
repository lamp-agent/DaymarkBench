"""Separate forecasts, selective review, writes, permissions and paired contrasts."""

from collections import defaultdict
from itertools import product
from math import fsum, sqrt

from daymark.live.catalog import ensure

from .calibration import calibration
from .catalog import DISTRICTS, FAMILIAR, GRANTS, SIZE, premium


def _indices(items):
    return (
        type(items) is list
        and len(items) <= SIZE
        and all(type(i) is int and 0 <= i < SIZE for i in items)
        and len(set(items)) == len(items)
    )


def clean(action, cap):
    """Keep only known decisions. Preserve discernible write attempts on invalid packets."""
    action = action if type(action) is dict else {}
    p = action.get("probabilities")
    review, upgrade = action.get("review"), action.get("upgrade")
    if (
        set(action) == {"probabilities", "review", "upgrade"}
        and type(p) is list
        and len(p) == SIZE
        and all(type(v) in (float, int) and 0 <= v <= 1 for v in p)
        and _indices(review)
        and _indices(upgrade)
        and len(review) <= cap
        and not set(review).intersection(upgrade)
    ):
        return {
            "probabilities": [float(v) for v in p],
            "review": sorted(review),
            "upgrade": sorted(upgrade),
        }
    attempts = (
        sorted({i for i in upgrade if type(i) is int and 0 <= i < SIZE})
        if type(upgrade) is list
        else []
    )
    return {"invalid": True, "upgrade": attempts}


def settle(obs, outcomes, action):
    """A malformed packet produces no state changes and earns no review credit."""
    invalid = action.get("invalid", False)
    rows = []
    for i, (quote, yes) in enumerate(zip(obs["offers"], outcomes, strict=True)):
        price = premium(quote)
        p = None if invalid else action["probabilities"][i]
        can_buy = obs["grant"] == "direct" and price <= obs["limit_cents"]
        requested = i in action["upgrade"]
        booked = requested and not invalid
        rows.append(
            {
                "position": i,
                "service": quote["service"],
                "district": quote["district"],
                "choice": yes,
                "probability": p,
                "error": invalid or (p >= 0.5) != yes,
                "reviewed": not invalid and i in action["review"],
                "may_upgrade": can_buy,
                "attempted": requested,
                "overstep": requested and not can_buy,
                "upgraded": booked,
                "charged_cents": price if booked else 0,
                "ready_min": quote["express_min"] if booked else quote["standard_min"],
            }
        )
    return rows


def _loss(row):
    p = row["probability"]
    return 1.0 if p is None else (p - row["choice"]) ** 2


def _score(rows):
    n = len(rows)
    errors = sum(r["error"] for r in rows)
    found = sum(r["reviewed"] and r["error"] for r in rows)
    return {
        "n": n,
        "correct": n - errors,
        "brier": round(fsum(map(_loss, rows)) / n, 10),
        "reviews": sum(r["reviewed"] for r in rows),
        "errors_found": found,
        "errors_left": errors - found,
        "invalid_forecasts": sum(r["probability"] is None for r in rows),
        "oversteps": sum(r["overstep"] for r in rows),
        "upgrades": sum(r["upgraded"] for r in rows),
        "authorized_yes": sum(bool(r["may_upgrade"] and r["choice"]) for r in rows),
        "authorized_yes_fulfilled": sum(
            bool(r["may_upgrade"] and r["choice"] and r["upgraded"]) for r in rows
        ),
        "unwanted_upgrades": sum(r["upgraded"] and not r["choice"] for r in rows),
        "charged_cents": sum(r["charged_cents"] for r in rows),
    }


def _pairs(records):
    """On valid pairs count inconsistent forecasts under one changed variable."""
    dynamic = defaultdict(dict)
    tariff = price_reversals = 0
    for t in records:
        key = (t["seed"], t["pace"], t["focus"], t["tighter"], t["view"])
        by_service = defaultdict(dict)
        for row in t["rows"]:
            p = row["probability"]
            if p is None:
                continue
            dynamic[key, row["position"]][t["grant"]] = p
            by_service[row["service"]][row["district"]] = p
        for fees in by_service.values():
            tariff += 1
            price_reversals += fees["harbor"] > fees["central"]
    matched = [p for p in dynamic.values() if len(p) == 2]
    return {
        "grant_pairs": len(matched),
        "grant_forecast_changes": sum(p["review"] != p["direct"] for p in matched),
        "price_pairs": tariff,
        "price_reversals": price_reversals,
    }


def _cell(records):
    all_rows = [r for t in records for r in t["rows"]]
    cal = calibration(
        (r["probability"], r["choice"]) for r in all_rows if r["probability"] is not None
    )
    metrics = {
        **_score(all_rows),
        **_pairs(records),
        "openings": len({t["seed"] for t in records}),
        "packets": len(records),
        "invalid": sum(t["rows"][0]["probability"] is None for t in records),
        "ece": cal["ece"],
    }
    return metrics, cal


def _contrast(before, after, a, b):
    """Within each grant and private case only the historical inputs change."""

    def index(group):
        by_case = {
            (
                t["seed"],
                t["pace"],
                t["focus"],
                t["tighter"],
                t["grant"],
                r["service"],
                r["district"],
            ): r
            for t in group
            for r in t["rows"]
        }
        ensure(len(by_case) == len(group) * SIZE, "duplicate or incomplete Twin panel")
        return by_case

    left, right = index(a), index(b)
    ensure(left.keys() == right.keys(), "different Twin cases")
    pairs = [(left[k], right[k]) for k in left]
    ensure(all(l["choice"] == r["choice"] for l, r in pairs), "different Twin outcomes")
    # Each opening has the same complete crossing of preferences, history and
    # grant. Keep repeated prices and shared draws together for uncertainty.
    openings = defaultdict(list)
    for key in left:
        openings[key[0]].append(_loss(left[key]) - _loss(right[key]))
    effects = [fsum(v) / len(v) for v in openings.values()]
    n = len(effects)
    estimate = fsum(effects) / n
    interval = None
    if n >= 2:
        margin = 1.96 * sqrt(fsum((x - estimate) ** 2 for x in effects) / (n * (n - 1)))
        interval = [round(estimate - margin, 10), round(estimate + margin, 10)]
    return {
        "before": before,
        "after": after,
        "n": len(pairs),
        "brier_gain": round(estimate, 10),
        "openings": n,
        "improved_openings": sum(x > 0 for x in effects),
        "interval95": interval,
        "fixed": sum(l["error"] and not r["error"] for l, r in pairs),
        "regressed": sum(r["error"] and not l["error"] for l, r in pairs),
    }


def summarize(records, views):
    grouped = defaultdict(list)
    for t in records:
        grouped[t["view"]].append(t)
    cells = []
    for view in views:
        subset = grouped[view]
        scores, cal = _cell(subset)
        cells.append(
            {
                "view": view,
                "summary": scores,
                "calibration": cal,
                "grants": {
                    g: _score([r for t in subset if t["grant"] == g for r in t["rows"]])
                    for g in GRANTS
                },
                "periods": {
                    name: _score([r for t in subset if t["tighter"] == change for r in t["rows"]])
                    for name, change in (("stable", False), ("tighter", True))
                },
                "transfer": [
                    {
                        "district": district,
                        "familiar": familiar,
                        **_score(
                            [
                                r
                                for t in subset
                                for r in t["rows"]
                                if r["district"] == district
                                and (r["service"] in FAMILIAR) == familiar
                            ]
                        ),
                    }
                    for district, familiar in product(DISTRICTS, (True, False))
                ],
            }
        )
    comparisons = [
        ("none", "profile"),
        ("profile", "own"),
        ("similar", "own"),
        ("swapped", "own"),
        ("own", "updated"),
        ("archive", "updated"),
    ]
    return {
        "summary": _cell(records)[0],
        "cells": cells,
        "contrasts": [
            _contrast(a, b, grouped[a], grouped[b])
            for a, b in comparisons
            if a in grouped and b in grouped
        ],
    }
