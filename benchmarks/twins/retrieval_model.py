"""Nested earlier-record retrieval policies from RETRIEVAL_PLAN.md, without outcomes."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from math import fsum, sqrt
from typing import NamedTuple

from .memory import FOLDS, fold_map
from .orientation_model import RIDGE, _dot, _halves, _panel, _priors, _solve

STRATEGIES = ("fixed", "ranked", "adaptive")
BUDGETS = (0, 1, 2, 4, 8)
MIN_CHILD = 32


class Record(NamedTuple):
    """One immutable reply, with no participant key or target information."""

    product: int
    cents: int
    earlier: int


def _advance(keys, selector, read, budget, history):
    while len(history) < budget:
        product = selector(keys, history)
        if type(product) is not int or product not in keys:
            raise ValueError("choose a context key")
        if any(item.product == product for item in history):
            raise ValueError("each key can be queried only once")
        cents, answer = read(product)
        if type(cents) is not int or cents < 0 or type(answer) is not int or answer not in (0, 1):
            raise ValueError("expected integer cents and a binary earlier answer")
        history += (Record(product, cents, answer),)
    return history


def replay(
    context: Iterable[int],
    selector: Callable[[tuple[int, ...], tuple[Record, ...]], int],
    read: Callable[[int], tuple[int, int]],
    budget: int,
) -> tuple[Record, ...]:
    """Replay a trusted Python selector on one episode of recorded history.

    Supply ordered integer product keys and a private read(product) callback
    returning (cents, earlier). Only a previously unused, valid choice triggers
    a read. selector(keys, history) receives two tuples and returns an integer
    product key. Give each participant and direction a fresh selector. This
    callback interface limits observations, but cannot sandbox Python code.
    """
    keys = tuple(context)
    if any(type(k) is not int for k in keys) or len(set(keys)) != len(keys):
        raise ValueError("expected distinct integer context keys")
    if type(budget) is not int or not 0 <= budget <= len(keys):
        raise ValueError("invalid query budget")
    return _advance(keys, selector, read, budget, ())


def _gain(answers, outcomes, members, minimum=0):
    """Between-group variance of the training target residual vectors."""
    groups = ([], [])
    for i in members:
        groups[answers[i]].append(i)
    left, right = groups
    a, b = len(left), len(right)
    if min(a, b) < minimum:
        return None
    if not a or not b:
        return 0.0
    distance = fsum(
        (fsum(y[i] for i in left) / a - fsum(y[i] for i in right) / b) ** 2 for y in outcomes
    )
    return (a * b / (a + b) ** 2) * distance


def _regress(gram, n, selected, targets):
    """Factor the selected submatrix of X'X + n*RIDGE*I once for all targets."""
    lower = [[0.0] * len(selected) for _ in selected]
    for i, p in enumerate(selected):
        for j in range(i + 1):
            cross = gram[p, selected[j]]
            partial = fsum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                lower[i][j] = sqrt(fsum((cross, n * RIDGE, -partial)))
            else:
                lower[i][j] = (cross - partial) / lower[j][j]
    return [_solve(lower, [gram[p, t] for p in selected]) for t in targets]


class _Direction:
    """One participant fold and target half. All learned statistics use training data."""

    def __init__(self, context, targets, training, columns, gram):
        self.context = tuple(context)
        self.targets = tuple(targets)
        self.n = len(training)
        self.gram = gram
        self.fits = {}
        self.answers = {p: bytes(person[p].earlier for person in training) for p in context}
        self.outcomes = tuple(columns[t] for t in targets)
        self.groups = {(): range(self.n)}
        gains = {p: _gain(self.answers[p], self.outcomes, self.groups[()]) for p in context}
        # Stable sorting preserves the frozen hash order on ties.
        self.ranked = tuple(sorted(context, key=gains.__getitem__, reverse=True))
        self.moves = {(): self.ranked[0]}

    def _members(self, path):
        if path not in self.groups:
            p, value = path[-1]
            answers = self.answers[p]
            self.groups[path] = tuple(i for i in self._members(path[:-1]) if answers[i] == value)
        return self.groups[path]

    def adaptive(self, keys, history):
        # Price information is used by the forecast but never conditions a split.
        path = tuple((r.product, r.earlier) for r in history)
        if path not in self.moves:
            members = self._members(path)
            used = {p for p, _ in path}
            choice = next(p for p in self.ranked if p not in used)
            if len(members) >= 2 * MIN_CHILD:
                best = -1.0
                for p in keys:
                    if p not in used:
                        gain = _gain(self.answers[p], self.outcomes, members, MIN_CHILD)
                        if gain is not None and gain > best:
                            best, choice = gain, p
            self.moves[path] = choice
        return self.moves[path]

    def selector(self, strategy):
        if strategy == "adaptive":
            return self.adaptive
        order = self.context if strategy == "fixed" else self.ranked
        return lambda keys, history: order[len(history)]

    def score(self, prior, history, items, scores):
        residuals = {r.product: r.earlier - prior.get((r.product, r.cents), 0.5) for r in history}
        # Cache by set in a canonical order. Never refit on the branch subset.
        selected = tuple(p for p in self.context if p in residuals)
        if selected not in self.fits:
            self.fits[selected] = _regress(self.gram, self.n, selected, self.targets)
        x = [residuals[p] for p in selected]
        for p, weights in zip(self.targets, self.fits[selected], strict=True):
            target = items[p]
            q = prior.get((p, target.cents), 0.5)
            scores[target.index] = q + _dot(x, weights)


def _fit_fold(training, halves):
    prior = _priors(training)
    products = halves[0] + halves[1]
    columns = {
        p: [items[p].earlier - prior[p, items[p].cents] for items in training] for p in products
    }
    gram = {}
    for i, p in enumerate(products):
        for q in products[: i + 1]:
            gram[p, q] = gram[q, p] = _dot(columns[p], columns[q])
    return prior, tuple(
        _Direction(halves[1 - half], targets, training, columns, gram)
        for half, targets in enumerate(halves)
    )


def forecasts(
    rows: list[dict],
) -> Iterator[tuple[str, int, list[float], dict[tuple[int, int], tuple[int, ...]]]]:
    """Yield (strategy, budget, row-aligned scores, query paths by person and target half).

    Paths are internal diagnostics keyed by participant. Aggregate them before
    publication. Query a history only when advancing to the next budget.
    """
    people = _panel(rows)
    folds = fold_map(rows)
    halves = _halves(people)
    models = [
        _fit_fold([people[p] for p in folds if folds[p] != fold], halves) for fold in range(FOLDS)
    ]
    for strategy in STRATEGIES:
        histories = {}
        for budget in BUDGETS:
            scores = [0.0] * len(rows)
            paths = {}
            for person, fold in folds.items():
                prior, directions = models[fold]
                items = people[person]

                def read(product, items=items):
                    record = items[product]
                    return record.cents, record.earlier

                for half, model in enumerate(directions):
                    key = person, half
                    trail = _advance(
                        model.context,
                        model.selector(strategy),
                        read,
                        budget,
                        histories.get(key, ()),
                    )
                    histories[key] = trail
                    paths[key] = tuple(r.product for r in trail)
                    model.score(prior, trail, items, scores)
            yield strategy, budget, scores, paths
