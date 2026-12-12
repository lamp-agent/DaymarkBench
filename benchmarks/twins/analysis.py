"""Compare person-specific and reassigned forecasts for identical offers."""

import argparse
import json
from collections import Counter, defaultdict
from math import fsum, sqrt
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import read_json, write_new

RESULT = Path(__file__).with_name("analysis.json")
REFERENCE = "earlier_response"
CONTROL = "always_no"
METRICS = ("accuracy", "other_person", "identity_lift", "both_correct", "both_reversed")
# Binary truth by forecast, indexed as 2 * truth + forecast.
CELLS = ("tn", "fp", "fn", "tp")


def _terms(counts):
    tn, fp, fn, tp = counts
    pos, neg = tp + fn, tn + fp
    n = pos + neg
    if n < 2:
        return (0,) * 6
    correct = tp + tn
    # Sum over ordered assignments of a *different* person's forecast.
    cross = (pos * (tp + fp) + neg * (tn + fn) - correct) / (n - 1)
    return n, correct, cross, pos * neg, tp * tn, fp * fn


def _rates(terms):
    n, hits, cross, discordant, both, reversed_pair = terms
    return (
        hits / n if n else None,
        cross / n if n else None,
        (hits - cross) / n if n else None,
        both / discordant if discordant else None,
        reversed_pair / discordant if discordant else None,
    )


def _jackknife(value, leave_one):
    """Normal interval with participant, not product or pair, as the sampling unit."""
    result = {"estimate": value, "se": None, "ci95": None}
    if value is None or len(leave_one) < 2 or None in leave_one:
        return result
    n = len(leave_one)
    mean = fsum(leave_one) / n
    se = sqrt((n - 1) / n * fsum((x - mean) ** 2 for x in leave_one))
    result.update(se=se, ci95=[value - 1.96 * se, value + 1.96 * se])
    return result


def _combine(x, y, sign=1):
    return tuple(a + sign * b for a, b in zip(x, y, strict=True))


def _score(groups, name):
    total = (0,) * 6
    changes = defaultdict(lambda: (0,) * 6)
    table = Counter()
    for group in groups:
        people = defaultdict(list)
        for row in group:
            if name == REFERENCE:
                forecast = row["earlier"]
            elif name == CONTROL:
                forecast = 0
            else:
                forecast = row["predictions"][name]
            people[2 * row["later"] + forecast].append(row["person"])
        counts = [len(people[i]) for i in range(4)]
        table.update(dict(zip(CELLS, counts, strict=True)))
        summary = _terms(counts)
        total = _combine(total, summary)
        # Only four possible leave-one changes per offer. Remove a participant
        # from every offer together, including any dyads they belong to.
        for i, ids in people.items():
            if not ids:
                continue
            reduced = counts.copy()
            reduced[i] -= 1
            delta = _combine(_terms(reduced), summary, -1)
            for person in ids:
                changes[person] = _combine(changes[person], delta)
    rates = _rates(total)
    replicates = {person: _rates(_combine(total, delta)) for person, delta in changes.items()}
    results = {
        key: _jackknife(rates[i], [rep[i] for rep in replicates.values()])
        for i, key in enumerate(METRICS)
    }
    return {
        "confusion": dict(table),
        "correct": total[1],
        "opposite_pairs": total[3],
        "both_correct_pairs": total[4],
        "both_reversed_pairs": total[5],
        "scores": results,
    }, replicates


def _round(value):
    if isinstance(value, dict):
        return {k: _round(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_round(v) for v in value]
    if type(value) is float:
        return round(value, 9)
    return value


def _difference(a, b):
    return None if a is None or b is None else a - b


def analyze(rows, *, strata=None):
    ensure(rows, "empty study")
    models = sorted(rows[0]["predictions"])
    ensure(models and not {REFERENCE, CONTROL}.intersection(models), "bad predictors")
    offers = defaultdict(list)
    seen = set()
    omitted = 0
    for row in rows:
        ensure(all(type(row[k]) is int for k in ("person", "product", "cents")), "bad keys")
        ensure(row["cents"] >= 0, "negative price")
        key = (row["person"], row["product"])
        ensure(key not in seen, "duplicate participant and product")
        seen.add(key)
        ensure(sorted(row["predictions"]) == models, "inconsistent predictor columns")
        values = [row["earlier"], row["later"], *row["predictions"].values()]
        ensure(all(v is None or (type(v) is int and v in (0, 1)) for v in values), "bad response")
        if None in values:
            omitted += 1
        else:
            block = strata[row["person"]] if strata is not None else 0
            offers[row["product"], row["cents"], block].append(row)
    groups = [
        sorted(group, key=lambda r: r["person"])
        for _, group in sorted(offers.items())
        if len(group) >= 2
    ]
    ensure(groups, "no matched offers")
    matched = sum(map(len, groups))
    study = {
        "version": "1.0.0",
        "coverage": {
            "input_rows": len(rows),
            "incomplete": omitted,
            "singletons": len(offers) - len(groups),
            "matched_rows": matched,
            "people": len({r["person"] for g in groups for r in g}),
            "products": len({g[0]["product"] for g in groups}),
            "matched_offers": len({(g[0]["product"], g[0]["cents"]) for g in groups}),
            **({"matched_offer_strata": len(groups)} if strata is not None else {}),
            "offers_with_disagreement": sum(len({r["later"] for r in g}) == 2 for g in groups),
            "later_yes": sum(r["later"] for g in groups for r in g),
        },
        "forecasts": {},
    }
    replicates = {}
    for name in [CONTROL, REFERENCE, *models]:
        result, replicates[name] = _score(groups, name)
        study["forecasts"][name] = result
    # Compare changing persona detail with the same released model, under common support.
    a, b = "text_gpt41_mini", "demographics_gpt41_mini"
    if {a, b} <= set(models):
        scores = study["forecasts"]
        study["text_minus_demographics_gpt41_mini"] = {
            key: _jackknife(
                _difference(
                    scores[a]["scores"][key]["estimate"], scores[b]["scores"][key]["estimate"]
                ),
                [_difference(rep[i], replicates[b][p][i]) for p, rep in replicates[a].items()],
            )
            for i, key in enumerate(METRICS)
        }
    return _round(study)


def study(rows, experiment):
    if experiment == "memory":
        from .memory import fold_map, predict

        # Hold the training cohort fixed under reassignment. Compare the public
        # forecasts on these same within-fold pairs for a denominator check.
        augmented = predict(rows)
        for original, new in zip(rows, augmented, strict=True):
            ensure(not original["predictions"].keys() & new["predictions"].keys(), "name clash")
            new["predictions"].update(original["predictions"])
        return analyze(augmented, strata=fold_map(rows))
    if experiment == "crossings":
        from .crossings import analyze as reversals

        return reversals(rows)
    ensure(experiment == "analysis", "unknown experiment")
    return analyze(rows)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, required=True, help="private dataset download directory")
    cli.add_argument("--study", choices=("analysis", "memory", "crossings"), default="analysis")
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--out", type=Path, help="save aggregate results without participant data")
    action.add_argument("--verify", action="store_true", help="compare to the checked-in analysis")
    args = cli.parse_args(argv)
    from .source import load

    result = study(load(args.cache), args.study)
    if args.verify:
        target = RESULT.with_name(args.study + ".json")
        ensure(result == read_json(target), "aggregate study mismatch")
        print(f"Verified {args.study} estimates and participant jackknife intervals.")
    elif args.out:
        write_new(args.out, result)
    else:
        print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
