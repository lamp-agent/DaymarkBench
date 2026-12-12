"""Cross-fitted pricing decisions with fixed, nested earlier-response budgets."""

from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from math import fsum, log
from typing import NamedTuple

FOLDS = 5
BUDGETS = (0, 4, 12, 39)
PREDICTIONS = tuple(f"earlier_{k}" for k in BUDGETS)


class _Observation(NamedTuple):
    index: int
    product: int
    cents: int
    earlier: int


def _project(rows):
    """Keep outcome labels and existing predictions out of the estimator."""
    people = defaultdict(dict)
    for i, row in enumerate(rows):
        person, product, cents, answer = (row[k] for k in ("person", "product", "cents", "earlier"))
        if not all(type(x) is int for x in (person, product, cents, answer)):
            raise ValueError("expected integer person, product, cents and earlier")
        if cents < 0 or answer not in (0, 1):
            raise ValueError("expected nonnegative cents and binary earlier")
        if product in people[person]:
            raise ValueError("duplicate product for one person")
        people[person][product] = _Observation(i, product, cents, answer)
    if any(len(items) <= max(BUDGETS) for items in people.values()):
        raise ValueError("each person needs at least 40 distinct products")
    return people


def fold_map(rows) -> dict[int, int]:
    """Return the participant split used for training and within-fold comparisons."""
    people = sorted({row["person"] for row in rows})
    if len(people) < FOLDS:
        raise ValueError("five person folds require at least five people")
    return {person: rank % FOLDS for rank, person in enumerate(people)}


def _training_odds(people, folds, held_out):
    """Smoothed yes/no counts from the other folds at each exact offer."""
    counts = Counter(
        (item.product, item.cents, item.earlier)
        for person, items in people.items()
        if folds[person] != held_out
        for item in items.values()
    )
    return {
        (product, cents): (1 + counts[product, cents, 1], 1 + counts[product, cents, 0])
        for product, cents, _ in counts
    }


def _order(person, product):
    key = f"price-history-v1/{person}/{product}".encode("ascii")
    return sha256(key).digest(), product


def _decisions(target_odds, history):
    """Evaluate the posterior score at the decision boundary. See MEMORY.md."""
    yes, no = target_odds
    terms = [log(yes / no)]
    decisions = {}
    for budget, name in zip(BUDGETS, PREDICTIONS, strict=True):
        while len(terms) <= budget:
            (other_yes, other_no), answer = next(history)
            # At offset -log(yes/no), the historical offer's adjusted
            # probability is a/(a+b). Its score term is answer - a/(a+b).
            a = other_yes * no
            b = other_no * yes
            terms.append((b if answer else -a) / (a + b))
        decisions[name] = int(fsum(terms) >= 0)
    return decisions


def predict(rows: list[dict]) -> list[dict]:
    """Return fresh rows in input order, replacing every predictions mapping."""
    people = _project(rows)
    folds = fold_map(rows)
    output = list(rows)
    for held_out in range(FOLDS):
        prior = _training_odds(people, folds, held_out)
        for person, items in people.items():
            if folds[person] != held_out:
                continue
            ordered = sorted(items.values(), key=lambda item: _order(person, item.product))
            offers = [(item, prior.get((item.product, item.cents), (1, 1))) for item in ordered]
            for target, odds in offers:
                history = (
                    (other_odds, other.earlier)
                    for other, other_odds in offers
                    if other.product != target.product
                )
                predictions = _decisions(odds, history)
                output[target.index] = {**rows[target.index], "predictions": predictions}
    return output
