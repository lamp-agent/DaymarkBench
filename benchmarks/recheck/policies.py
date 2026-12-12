"""Frozen retest rankings in PLAN.md. Only training rows contain both waves."""

from __future__ import annotations

from collections import defaultdict
from functools import partial
from math import fsum

_PRIOR = (0.25, 0.5, 0.25)
_MULTIPLIERS = (0.5, 1.0, 2.0)


def _key(product, risk):
    # Keep full precision for updating the posterior. Round only to compare.
    return -round(risk, 12), product


def _mean(weights, probabilities):
    return fsum(w * p for w, p in zip(weights, probabilities, strict=True))


def _probability(odds):
    return odds / (1 + odds)


class _Policy:
    """Each call conditions only on its argument, so alternate receipts can be replayed."""

    def __init__(self, name, earlier, risks, components):
        self.name = name
        self.earlier = earlier
        self.risks = risks
        self.components = components
        self.order = sorted(risks, key=lambda p: _key(p, risks[p]))

    def _posterior(self, receipts):
        weights = _PRIOR
        for receipt in receipts:
            product = receipt["product"]
            changed = self.earlier[product] != receipt["later"]
            if self.name == "inverted":
                changed = not changed
            likelihood = self.components[product]
            update = [
                w * (p if changed else 1 - p) for w, p in zip(weights, likelihood, strict=True)
            ]
            normalizer = fsum(update)
            weights = tuple(v / normalizer for v in update)
        return weights

    def choose(self, receipts):
        used = {r["product"] for r in receipts}
        if len(used) != len(receipts) or not used.issubset(self.earlier):
            raise ValueError("expected distinct previously checked products")
        if len(used) == len(self.order):
            raise ValueError("no unchecked products")
        if not used or self.name not in ("adaptive", "inverted"):
            return next(p for p in self.order if p not in used)
        weights = self._posterior(receipts)
        return min(
            (p for p in self.order if p not in used),
            key=lambda p: _key(p, _mean(weights, self.components[p])),
        )


def _pair():
    return [0, 0]


def _train(name, training_rows):
    """Pool counts once per training fold. No row or participant ID is retained."""
    offers = defaultdict(_pair)
    cells = defaultdict(_pair)
    groups = defaultdict(_pair)
    population = [0, 0]
    for row in training_rows:
        p, cents, old = row["product"], row["cents"], row["earlier"]
        if name == "surprise":
            offers[p, cents][old] += 1
            continue
        changed = int(row["later"] != old)
        cells[p, cents, old][changed] += 1
        groups[p, old][changed] += 1
        population[old] += 1

    def create(history):
        earlier = {item["product"]: item["earlier"] for item in history}
        if len(earlier) != len(history):
            raise ValueError("expected one stored answer per product")
        yes = sum(earlier.values())
        no = len(earlier) - yes
        risks, components = {}, {}
        for item in history:
            p, cents = item["product"], item["cents"]
            old = earlier[p]
            if name == "surprise":
                counts = offers.get((p, cents), (0, 0))
                risks[p] = (counts[1 - old] + 1) / (sum(counts) + 2)
                continue

            group = groups.get((p, old), (0, 0))
            base = (group[1] + 1) / (sum(group) + 2)
            cell = cells.get((p, cents, old), (0, 0))
            risk = (cell[1] + 20 * base) / (sum(cell) + 20)
            if name == "cell":
                risks[p] = risk
                continue

            # Remove this product at all prices from both earlier-response pools.
            personal = (yes - old + 5) / (no - (1 - old) + 5)
            other_yes = population[1] - sum(groups.get((p, 1), (0, 0)))
            other_no = population[0] - sum(groups.get((p, 0), (0, 0)))
            h = personal / ((other_yes + 5) / (other_no + 5))
            odds = risk / (1 - risk)
            odds = odds / h if old else odds * h
            if name == "history":
                risks[p] = _probability(odds)
                continue

            components[p] = tuple(_probability(odds / z if old else odds * z) for z in _MULTIPLIERS)
            risks[p] = _mean(_PRIOR, components[p])
        return _Policy(name, earlier, risks, components)

    return create


TRAINERS = {
    name: partial(_train, name)
    for name in ("surprise", "cell", "history", "static", "adaptive", "inverted")
}
