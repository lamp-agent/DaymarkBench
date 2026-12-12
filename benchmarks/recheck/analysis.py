"""Check a fixed number of stored answers against an observed survey retest."""

from collections import Counter
from math import sqrt
from statistics import stdev

from benchmarks.twins.analysis import _round
from benchmarks.twins.memory import FOLDS, fold_map
from daymark.live.catalog import ensure

from .engine import collect, split, verify
from .policies import TRAINERS

BUDGETS = (1, 2, 4, 8)
PRIMARY = 4


def _delta(values, folds):
    """One paired difference per person. Keep all ties in the denominator."""
    ensure(len(values) == len(folds), "unmatched counts")
    n = len(values)
    mean = sum(values) / n
    se = stdev(values) / sqrt(n)
    per_fold = []
    for fold in range(FOLDS):
        diffs = [value for value, key in zip(values, folds, strict=True) if key == fold]
        per_fold.append(
            {"people": len(diffs), "difference": sum(diffs), "mean": sum(diffs) / len(diffs)}
        )
    return {
        "total": sum(values),
        "mean": mean,
        "se": se,
        "ci95": [mean - 1.96 * se, mean + 1.96 * se],
        "gained": sum(x > 0 for x in values),
        "lost": sum(x < 0 for x in values),
        "tied": values.count(0),
        "folds": per_fold,
    }


def _forced_paths(panel):
    """Compute both potential second choices before selecting the observed branch."""
    folds = fold_map(row for items in panel.values() for row in items)
    forced = {}
    for held in range(FOLDS):
        train = [r.copy() for p, items in panel.items() if folds[p] != held for r in items]
        create = TRAINERS["adaptive"](train)
        for p, items in panel.items():
            if folds[p] != held:
                continue
            history = [{k: r[k] for k in ("product", "cents", "earlier")} for r in items]
            first = create(history).choose([])
            possible = {r["product"] for r in items}
            seconds = []
            for bit in (0, 1):
                policy = create(history)
                ensure(policy.choose([]) == first, "different first question")
                second = policy.choose([{"product": first, "later": bit}])
                ensure(type(second) is int and second in possible and second != first, "bad fork")
                seconds.append(second)
            forced[p] = first, seconds
    return forced


def _forks(records, forced, labels):
    results = Counter(
        dict.fromkeys(
            (
                "different_questions",
                "true_hits",
                "opposite_hits",
                "static_hits",
                "distinct_true_hits",
                "distinct_opposite_hits",
                "distinct_static_hits",
                "different_from_static",
            ),
            0,
        )
    )
    diffs, vs_fixed, folds = [], [], []
    for entry in records:
        p, paths = entry["person"], entry["paths"]
        first, seconds = forced[p]
        actual = labels[p][first]["later"]
        current, alternative = seconds[actual], seconds[1 - actual]
        ensure(
            paths["adaptive"][:2] == [first, current]
            and paths["inverted"][:2] == [first, alternative]
            and paths["static"][0] == first,
            "recordings disagree with the forced forks",
        )
        fixed = paths["static"][1]
        distinct = current != alternative
        results["different_questions"] += distinct
        results["different_from_static"] += current != fixed
        hits = []
        for name, product in (("true", current), ("opposite", alternative), ("static", fixed)):
            target = labels[p][product]
            hit = int(target["earlier"] != target["later"])
            results[name + "_hits"] += hit
            results["distinct_" + name + "_hits"] += distinct * hit
            hits.append(hit)
        diffs.append(hits[0] - hits[1])
        vs_fixed.append(hits[0] - hits[2])
        folds.append(entry["fold"])
    return {
        **results,
        "true_minus_opposite": _delta(diffs, folds),
        "true_minus_static": _delta(vs_fixed, folds),
    }


def _summary(paths, labels, flips, population, k):
    hits = []
    yes_to_no = no_to_yes = 0
    for path, actual in zip(paths, labels, strict=True):
        items = [actual[j] for j in path]
        losses = sum(r["earlier"] > r["later"] for r in items)
        additions = sum(r["earlier"] < r["later"] for r in items)
        hits.append(losses + additions)
        yes_to_no += losses
        no_to_yes += additions
    found, reviews = sum(hits), len(hits) * k
    return hits, {
        "hits": found,
        "yes_to_no": yes_to_no,
        "no_to_yes": no_to_yes,
        "remaining": flips - found,
        "after_review_accuracy": 1 - (flips - found) / population,
        "fraction_of_changes_found": found / flips if flips else None,
        "reviews_per_hit": reviews / found if found else None,
        "people_without_hits": hits.count(0),
        "zero_hit_share": hits.count(0) / len(hits),
    }


def _budget(records, labels, changes, size, k):
    paths = {name: [entry["paths"][name][:k] for entry in records] for name in TRAINERS}
    aligned = [labels[e["person"]] for e in records]
    folds = [e["fold"] for e in records]
    people, flips = len(records), sum(changes)
    hits, results = {}, {}
    for name, order in paths.items():
        hits[name], results[name] = _summary(order, aligned, flips, people * size, k)
    checks = {}
    for baseline in ("static", "cell", "history", "surprise", "inverted"):
        diffs = [a - b for a, b in zip(hits["adaptive"], hits[baseline], strict=True)]
        pairs = list(zip(paths["adaptive"], paths[baseline], strict=True))
        checks[baseline] = {
            **_delta(diffs, folds),
            "different_paths": sum(a != b for a, b in pairs),
            "different_sets": sum(set(a) != set(b) for a, b in pairs),
        }
    return {
        "reviews": k * people,
        "random_expected_hits": k * flips / size,
        "hindsight_max_hits": sum(min(k, x) for x in changes),
        "policies": results,
        "adaptive_minus": checks,
    }


def _verdict(primary):
    if primary["ci95"][0] > 0 and sum(f["difference"] > 0 for f in primary["folds"]) >= 4:
        return "advantage"
    if primary["ci95"][1] < 0 and sum(f["difference"] < 0 for f in primary["folds"]) >= 4:
        return "disadvantage"
    return "inconclusive"


def analyze(rows):
    panel = split(rows)
    size = len(next(iter(panel.values())))
    ensure(size >= max(BUDGETS), "insufficient items")
    forks = _forced_paths(panel)
    records = verify(rows, collect(rows, TRAINERS, max(BUDGETS)), TRAINERS, max(BUDGETS))
    labels = {p: {r["product"]: r for r in items} for p, items in panel.items()}
    changes = [sum(r["earlier"] != r["later"] for r in items) for items in panel.values()]
    budgets = {str(k): _budget(records, labels, changes, size, k) for k in BUDGETS}
    primary = budgets[str(PRIMARY)]["adaptive_minus"]["static"]
    return _round(
        {
            "plan": "c3f0d42",
            "people": len(panel),
            "products": size,
            "responses": len(rows),
            "changes": sum(changes),
            "unchanged_people": changes.count(0),
            "primary_budget": PRIMARY,
            "primary_adaptive_vs_static": _verdict(primary),
            "second_question": _forks(records, forks, labels),
            "budgets": budgets,
        }
    )
