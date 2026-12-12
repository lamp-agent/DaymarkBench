"""Cross-fit trusted sequential policies and retain only their query paths.

Trainers must fit a fresh model per call and keep no state across folds. Policy
factories must start a fresh session for each participant. The engine controls
the information passed to these callbacks, which run in the caller's process.
"""

from collections.abc import Mapping

from benchmarks.twins.memory import FOLDS, fold_map

_FIELDS = ("person", "product", "cents", "earlier", "later")


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def split(rows: list[dict]) -> dict[int, list[dict]]:
    """Copy the five numeric fields into a complete, sorted participant panel."""
    _check(type(rows) is list, "expected a list of rows")
    panel = {}
    for row in rows:
        _check(
            type(row) is dict and all(type(row.get(k)) is int for k in _FIELDS),
            "expected integer person, product, cents, earlier and later",
        )
        _check(
            row["cents"] >= 0 and row["earlier"] in (0, 1) and row["later"] in (0, 1),
            "expected nonnegative cents and binary responses",
        )
        products = panel.setdefault(row["person"], {})
        product = row["product"]
        _check(product not in products, "duplicate product for participant")
        products[product] = {k: row[k] for k in _FIELDS}
    _check(len(panel) >= FOLDS, "expected at least five participants")
    common = next(iter(panel.values())).keys()
    _check(
        all(items.keys() == common for items in panel.values()),
        "participants must have the same product set",
    )
    order = sorted(common)
    return {person: [panel[person][p] for p in order] for person in sorted(panel)}


def _panel(rows, budget):
    people = split(rows)
    _check(
        type(budget) is int and 1 <= budget <= len(next(iter(people.values()))),
        "budget must be a positive integer within the product count",
    )
    folds = fold_map(row for items in people.values() for row in items)
    return people, folds


def _names(names):
    _check(not isinstance(names, str), "expected a collection of policy names")
    try:
        keys = list(names)
    except TypeError:
        raise ValueError("expected a collection of policy names") from None
    if (
        not keys
        or not all(type(k) is str and k.strip() and k.isprintable() for k in keys)
        or len(set(keys)) != len(keys)
    ):
        raise ValueError("expected unique, nonempty policy names")
    return sorted(keys)


def _play(create, items, budget):
    history = [{k: row[k] for k in ("product", "cents", "earlier")} for row in items]
    remaining = {row["product"]: row["later"] for row in items}
    choose = getattr(create(history), "choose", None)
    _check(callable(choose), "create must return a policy with choose(receipts)")
    path, receipts = [], []
    for _ in range(budget):
        # All projected values are immutable integers. Copy every mutable container
        # so a callback cannot rewrite earlier receipts or another policy's inputs.
        product = choose([receipt.copy() for receipt in receipts])
        if type(product) is not int or product not in remaining:
            raise ValueError("choose must return an unqueried integer product ID")
        path.append(product)
        receipts.append({"product": product, "later": remaining.pop(product)})
    return path


def collect(rows: list[dict], trainers: Mapping, budget: int = 8) -> list[dict]:
    """Fit each trainer on four folds and collect paths for the remaining fold.

    Pass a mapping from names to train(training_rows) functions. Each returns a
    create(history) factory. A session's choose(receipts) sees only earlier
    decisions from this session in chronological order.
    """
    _check(isinstance(trainers, Mapping), "expected a mapping of trainers")
    trainers = dict(trainers)
    names = _names(trainers)
    _check(all(callable(train) for train in trainers.values()), "expected callable trainers")
    people, folds = _panel(rows, budget)
    records = [{"person": p, "fold": folds[p], "paths": {}} for p in people]
    for held in range(FOLDS):
        training = [r for p, items in people.items() if folds[p] != held for r in items]
        test = [record for record in records if record["fold"] == held]
        for name in names:
            create = trainers[name]([r.copy() for r in training])
            _check(callable(create), "train must return a callable policy factory")
            for record in test:
                record["paths"][name] = _play(create, people[record["person"]], budget)
            del create
    return records


def verify(rows: list[dict], paths: list[dict], names, budget: int = 8) -> list[dict]:
    """Validate and copy a path log without calling policies or asserting its origin."""
    names = _names(names)
    people, folds = _panel(rows, budget)
    if type(paths) is not list or len(paths) != len(people):
        raise ValueError("expected one path record per participant")
    products = {r["product"] for r in next(iter(people.values()))}
    expected = set(names)
    result = []
    for person, record in zip(people, paths, strict=True):
        if (
            type(record) is not dict
            or set(record) != {"person", "fold", "paths"}
            or type(record["person"]) is not int
            or record["person"] != person
            or type(record["fold"]) is not int
            or record["fold"] != folds[person]
        ):
            raise ValueError("invalid participant order, record keys or fold assignment")
        queries = record["paths"]
        if type(queries) is not dict or queries.keys() != expected:
            raise ValueError("policy names differ from expected names")
        checked = {}
        for name in names:
            path = queries[name]
            if (
                type(path) is not list
                or len(path) != budget
                or not all(type(k) is int and k in products for k in path)
                or len(set(path)) != budget
            ):
                raise ValueError("expected a full path of distinct integer product IDs")
            checked[name] = path.copy()
        result.append({"person": person, "fold": folds[person], "paths": checked})
    return result
