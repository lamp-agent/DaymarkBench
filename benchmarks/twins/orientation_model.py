"""Two-way product holdout and participant cross-fitting specified in PLAN.md."""

from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
from math import fsum, sqrt
from typing import NamedTuple

from .memory import FOLDS, fold_map

HALF_SIZE = 20
RIDGE = 0.05


class _Offer(NamedTuple):
    index: int
    cents: int
    earlier: int


def _panel(rows):
    """Only these four input fields may influence the predictions."""
    people = defaultdict(dict)
    for i, row in enumerate(rows):
        person, product, cents, answer = (row[k] for k in ("person", "product", "cents", "earlier"))
        if not all(type(v) is int for v in (person, product, cents, answer)):
            raise ValueError("expected integer person, product, cents and earlier")
        if cents < 0 or answer not in (0, 1):
            raise ValueError("expected nonnegative cents and binary earlier")
        if product in people[person]:
            raise ValueError("duplicate person-product observation")
        people[person][product] = _Offer(i, cents, answer)
    return people


def _halves(people):
    def key(product):
        message = f"daymark-context-v1:{product}".encode("ascii")
        return sha256(message).digest(), product

    products = next(iter(people.values())).keys()
    if len(products) != 2 * HALF_SIZE or any(p.keys() != products for p in people.values()):
        raise ValueError("all participants must have the same 40 products")
    ordered = sorted(products, key=key)
    return ordered[:HALF_SIZE], ordered[HALF_SIZE:]


def _priors(training):
    counts = defaultdict(lambda: [1, 2])
    for person in training:
        for product, item in person.items():
            pair = counts[product, item.cents]
            pair[0] += item.earlier
            pair[1] += 1
    return {offer: yes / total for offer, (yes, total) in counts.items()}


def _dot(a, b):
    return fsum(x * y for x, y in zip(a, b, strict=True))


def _factor(columns):
    """Cholesky factor of X'X + n*RIDGE*I for the mean-loss objective."""
    penalty = len(columns[0]) * RIDGE
    lower = [[0.0] * len(columns) for _ in columns]
    for i, a in enumerate(columns):
        for j in range(i + 1):
            cross = _dot(a, columns[j])
            partial = fsum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                lower[i][j] = sqrt(fsum((cross, penalty, -partial)))
            else:
                lower[i][j] = (cross - partial) / lower[j][j]
    return lower


def _solve(lower, rhs):
    """Solve L L' b = rhs by forward and backward substitution."""
    size = len(lower)
    values = [0.0] * size
    for i in range(size):
        known = fsum(lower[i][k] * values[k] for k in range(i))
        values[i] = (rhs[i] - known) / lower[i][i]
    for i in reversed(range(size)):
        known = fsum(lower[k][i] * values[k] for k in range(i + 1, size))
        values[i] = (values[i] - known) / lower[i][i]
    return values


def _fit(columns, context, targets):
    features = [columns[p] for p in context]
    lower = _factor(features)
    return {p: _solve(lower, [_dot(feature, columns[p]) for feature in features]) for p in targets}


def predictions(rows: list[dict]) -> list[dict]:
    """Score each held-out row once from its opposite half. Preserve input order."""
    people = _panel(rows)
    folds = fold_map(rows)
    halves = _halves(people)
    output = [{} for _ in rows]
    for fold in range(FOLDS):
        training = [people[p] for p in folds if folds[p] != fold]
        prior = _priors(training)
        columns = {
            product: [
                person[product].earlier - prior[product, person[product].cents]
                for person in training
            ]
            for product in halves[0] + halves[1]
        }
        for half, targets in enumerate(halves):
            context = halves[1 - half]
            weights = _fit(columns, context, targets)
            for person, assigned in folds.items():
                if assigned != fold:
                    continue
                items = people[person]
                x = [items[p].earlier - prior.get((p, items[p].cents), 0.5) for p in context]
                shift = fsum(x) / len(x)
                for product in targets:
                    item = items[product]
                    q = prior.get((product, item.cents), 0.5)
                    output[item.index] = {
                        "person": person,
                        "product": product,
                        "fold": fold,
                        "half": half,
                        "additive": q + shift,
                        "specific": q + _dot(x, weights[product]),
                    }
    return output
