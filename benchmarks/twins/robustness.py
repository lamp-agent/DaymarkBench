"""The two fixed sensitivity checks in ROBUSTNESS_PLAN.md."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from math import isfinite
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import read_json, write_new

from . import orientation_model
from .analysis import _jackknife, _round
from .memory import FOLDS, fold_map
from .orientation import TOLERANCE, _rectangles

PLAN = "0399497"
RESULT = Path(__file__).with_name("robustness.json")
MODELS = ("specific", "restricted")
METRICS = ("orientation", "ordinal_net")
_HALF = Fraction(1, 2)
_PENALTY = Fraction(str(orientation_model.RIDGE))
_TOL = Fraction(str(TOLERANCE))


def _priors(training):
    """Exact smoothed offer probabilities for the one-dimensional control."""
    counts = defaultdict(lambda: [1, 2])
    for person in training:
        for product, item in person.items():
            cell = counts[product, item.cents]
            cell[0] += item.earlier
            cell[1] += 1
    return {key: Fraction(*pair) for key, pair in counts.items()}


def _mean(person, prior, context):
    # Form the sum of observations and the sum of probabilities separately.
    # Exact arithmetic keeps equal residual means equal, even across prices.
    yes = sum(person[j].earlier for j in context)
    expected = sum(prior.get((j, person[j].cents), _HALF) for j in context)
    return (yes - expected) / len(context)


def _slopes(training, prior, context, targets):
    means = [_mean(person, prior, context) for person in training]
    # A common feature coefficient b/k incurs k*(b/k)^2 = b^2/k.
    denominator = sum(m * m for m in means) + len(training) * _PENALTY / len(context)
    coefficients = {}
    for j in targets:
        cross = sum(
            m * (person[j].earlier - prior[j, person[j].cents])
            for m, person in zip(means, training, strict=True)
        )
        coefficients[j] = cross / denominator
    return coefficients


def predictions(inputs):
    """Retain the original ridge implementation and score its restriction exactly."""
    scores = orientation_model.predictions(inputs)
    panel = orientation_model._panel(inputs)
    folds = fold_map(inputs)
    halves = orientation_model._halves(panel)
    for fold in range(FOLDS):
        training = [panel[p] for p in folds if folds[p] != fold]
        prior = _priors(training)
        for half, targets in enumerate(halves):
            context = halves[1 - half]
            slopes = _slopes(training, prior, context, targets)
            for who, assigned in folds.items():
                if assigned != fold:
                    continue
                person = panel[who]
                m = _mean(person, prior, context)
                for j in targets:
                    item = person[j]
                    q = prior.get((j, item.cents), _HALF)
                    scores[item.index]["restricted"] = q + slopes[j] * m
    return scores


def _design(rows, scores):
    ensure(rows and len(rows) == len(scores), "unmatched forecast count")
    groups = [defaultdict(dict), defaultdict(dict)]
    folds, halves = {}, {}
    for row, score in zip(rows, scores, strict=True):
        who, item, price = row["person"], row["product"], row["cents"]
        ensure((who, item) == (score["person"], score["product"]), "forecast alignment mismatch")
        ensure(all(type(x) is int for x in (who, item, price)) and price >= 0, "invalid key")
        ensure(type(row["later"]) is int and row["later"] in (0, 1), "invalid outcome")
        fold, half = score["fold"], score["half"]
        ensure(
            type(fold) is int and fold in range(FOLDS) and folds.setdefault(who, fold) == fold,
            "bad fold",
        )
        ensure(
            type(half) is int and half in (0, 1) and halves.setdefault(item, half) == half,
            "bad product half",
        )
        column = groups[half][item]
        ensure(who not in column, "duplicate row")
        values = tuple(score[k] for k in MODELS)
        ensure(all(map(isfinite, values)), "nonfinite score")
        column[who] = (fold, price, row["later"], values)
    ensure(all(groups) and len(rows) == len(halves) * len(folds), "incomplete panel")
    return groups, sorted(folds)


def _record(counts, ax, ay, bx, by, tolerance):
    """A chose X and B chose Y. Only the difference-in-differences has a tie band."""
    a, b = ax - ay, bx - by
    contrast = a - b
    point = 1 if contrast > tolerance else 0 if contrast < -tolerance else 0.5
    counts[{1: "wins", 0: "losses", 0.5: "ties"}[point]] += 1
    counts["nonzero_direction_ties"] += point == 0.5 and contrast != 0

    ordinal = int(a > 0 > b) - int(a < 0 < b)
    counts["ordinal_correct"] += ordinal == 1
    counts["ordinal_reversed"] += ordinal == -1
    counts["ordinal_ties"] += a == 0 or b == 0
    counts["same_order"] += (a > 0 and b > 0) or (a < 0 and b < 0)
    counts["near_zero_order"] += 0 < abs(a) <= tolerance or 0 < abs(b) <= tolerance
    counts["all_correct"] += ax >= 0.5 > ay and by >= 0.5 > bx
    counts["all_reversed"] += ay >= 0.5 > ax and bx >= 0.5 > by
    return point, ordinal


class _Tally:
    def __init__(self):
        self.counts = {name: Counter() for name in MODELS}
        self.exposure = Counter()
        self.removed = {(name, metric): Counter() for name in MODELS for metric in METRICS}

    def add(self, columns, people):
        for (a, ax, ay), (b, bx, by) in _rectangles(columns, people):
            self.exposure[a] += 1
            self.exposure[b] += 1
            for i, name in enumerate(MODELS):
                tolerance = _TOL if name == "restricted" else TOLERANCE
                values = _record(self.counts[name], ax[i], ay[i], bx[i], by[i], tolerance)
                for metric, credit in zip(METRICS, values, strict=True):
                    removed = self.removed[name, metric]
                    removed[a] += credit
                    removed[b] += credit

    def merge(self, other):
        self.exposure.update(other.exposure)
        for name, counts in self.counts.items():
            counts.update(other.counts[name])
        for key, removed in self.removed.items():
            removed.update(other.removed[key])

    def report(self, people):
        n = sum(self.exposure.values()) // 2

        def interval(removed):
            # Each rectangle's credit occurs for both endpoints. A deletion removes it once.
            total = sum(removed.values()) / 2
            leave_one = [
                (total - removed[i]) / (n - self.exposure[i]) if n > self.exposure[i] else None
                for i in people
            ]
            return _jackknife(total / n if n else None, leave_one)

        estimates = {}
        for name, c in self.counts.items():
            ensure(c["wins"] + c["ties"] + c["losses"] == n, "missing direction")
            ensure(
                sum(
                    c[k]
                    for k in ("ordinal_correct", "ordinal_reversed", "ordinal_ties", "same_order")
                )
                == n,
                "missing ordinal comparison",
            )
            estimates[name] = {
                **{
                    key: c[key]
                    for key in (
                        "wins",
                        "ties",
                        "losses",
                        "nonzero_direction_ties",
                        "ordinal_correct",
                        "ordinal_reversed",
                        "ordinal_ties",
                        "same_order",
                        "near_zero_order",
                        "all_correct",
                        "all_reversed",
                    )
                },
                **{metric: interval(self.removed[name, metric]) for metric in METRICS},
            }
        # Difference first, then delete the same member from both forecasts.
        delta = {}
        for metric in METRICS:
            x, y = (self.removed[name, metric] for name in MODELS)
            delta[metric] = interval({i: x[i] - y[i] for i in people})
        return {
            "rectangles": n,
            "represented": len(self.exposure),
            "forecasts": estimates,
            "specific_minus_restricted": delta,
        }


def evaluate(rows, scores):
    groups, people = _design(rows, scores)
    overall = _Tally()
    per_half = {}
    for h, columns in enumerate(groups):
        part = _Tally()
        part.add(columns, people)
        per_half[str(h)] = part.report(people)
        overall.merge(part)
    return _round(
        {
            "plan_commit": PLAN,
            "people": len(people),
            "tolerance": TOLERANCE,
            "overall": overall.report(people),
            "target_half": per_half,
        }
    )


def analyze(rows):
    visible = [{k: r[k] for k in ("person", "product", "cents", "earlier")} for r in rows]
    return evaluate(rows, predictions(visible))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, required=True)
    target = cli.add_mutually_exclusive_group(required=True)
    target.add_argument("--verify", action="store_true")
    target.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    from .source import load

    result = analyze(load(args.cache))
    if args.verify:
        ensure(result == read_json(RESULT), "robustness results differ from archive")
        print("Verified restricted slopes, direction and strict ordinal comparisons.")
    else:
        write_new(args.out, result)


if __name__ == "__main__":
    main()
