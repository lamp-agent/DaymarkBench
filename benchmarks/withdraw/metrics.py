"""Matched-record contrasts and per-person Brier scores with aggregate replay."""

from collections import Counter, defaultdict
from dataclasses import replace
from fractions import Fraction as F

from daymark.live.catalog import ensure

from .policy import ARMS, WEIGHTS, blend, predictions, timeline

METHODS = ("zero", "context", "memory", "recent", "tuned")
SCALE = 10**12


def _units(x):
    return round(x * SCALE)


def _ratio(n, d):
    return None if not d else float(round(F(n, d), 10))


def _moments(y, prob):
    # Squared loss averaged over binary items = y + p^2 - 2*p*y.
    return (y, prob * prob, prob * y)


def _mean(values):
    return sum(values, F(0)) / len(values)


def _case(f):
    y = F(f.misses, f.view.items)
    return y, predictions(f.view)


def _gain(f):
    y, p = _case(f)
    return (p["context"] - p["memory"]) * (p["context"] + p["memory"] - 2 * y)


def _totals(values):
    return [_units(sum(col, F(0))) for col in zip(*values, strict=True)]


def _wave(batch, flow):
    risks = [_case(f) for f in batch]
    rooms = defaultdict(list)
    for f in batch:
        rooms[f.classroom].append(_gain(f))
    differences = [_mean(records) for records in rooms.values()]
    gain = sum(map(sum, rooms.values()), F(0))
    dropped = [
        (gain - sum(records)) / (len(batch) - len(records))
        for records in rooms.values()
        if len(records) < len(batch)
    ]
    weights = Counter(f.view.weight for f in batch)
    return {
        **flow,
        "n": len(batch),
        "items": sum(f.view.items for f in batch),
        "misses": sum(f.misses for f in batch),
        "classes": len(rooms),
        "cold": sum(not any(p.items for p in f.view.history) for f in batch),
        "weights": {key: weights[key] for key in WEIGHTS},
        "moments": {
            k: _totals([_moments(y, p[k]) for y, p in risks]) if batch else [0] * 3 for k in METHODS
        },
        "positive": sum(x > 0 for x in differences),
        "class_sum": _units(sum(differences)),
        "deletion": [_units(min(dropped)), _units(max(dropped))] if dropped else None,
    }


def groups(batch, strict):
    """The match key contains no independent test scores."""
    cells = defaultdict(list)
    for f in batch:
        v = f.view
        if sum(p.items for p in v.history) == 0:
            continue
        mask = tuple(p.session for p in v.history) if strict else ()
        cells[f.classroom, v.practice, mask].append(f)
    return [cell for cell in cells.values() if len(cell) > 1]


def _pairs(batch, strict, score=None):
    cells = groups(batch, strict)
    own = []
    context = []
    cross = hits = uniform = oracle = F(0)
    for cell in cells:
        # Apart from history, every input must be identical. Only then is
        # reusing a peer's prediction equivalent to rerunning the policy.
        ensure(
            all(replace(f.view, history=()) == replace(cell[0].view, history=()) for f in cell),
            "match changed context",
        )
        risks = [
            blend(f.view.context, f.view.history) if score is None else score(f.view) for f in cell
        ]
        ensure(all(type(p) in (int, F) and 0 <= p <= 1 for p in risks), "invalid risk")
        actual = [F(f.misses, f.view.items) for f in cell]
        high = max(risks)
        total = sum(risks, F(0))
        for f, y, p in zip(cell, actual, risks, strict=True):
            context.append(_moments(y, f.view.context))
            own.append(_moments(y, p))
            # Swapping whole histories permutes p, so the summed squares stay fixed.
            cross += y * (total - p) / (len(cell) - 1)
        hits += _mean([y for y, p in zip(actual, risks, strict=True) if p == high])
        uniform += _mean(actual)
        oracle += max(actual)
    return {
        "n": len(own),
        "groups": len(cells),
        "pairs": sum(len(c) * (len(c) - 1) // 2 for c in cells),
        "own": _totals(own) if own else [0] * 3,
        "context": _totals(context) if context else [0] * 3,
        "peer_cross": _units(cross),
        "hits": _units(hits),
        "uniform": _units(uniform),
        "oracle": _units(oracle),
    }


def collect(lessons, scenario):
    """Keep aggregate sufficient sums for each arm and for the pooled results."""
    data = {k: {"rounds": {}} for k in ("pooled", *ARMS)}
    for session, wave, sizes in timeline(lessons, scenario):
        for arm, result in data.items():
            if arm == "pooled":
                batch = wave
                flow = {key: sum(size[key] for size in sizes.values()) for key in sizes[ARMS[0]]}
            else:
                batch = [f for f in wave if f.view.arm == arm]
                flow = sizes[arm]
            result["rounds"][str(session)] = _wave(batch, flow)
            if session == 4:
                result["strict"] = _pairs(batch, True)
                result["relaxed"] = _pairs(batch, False)
    return data


def _counts(row, names):
    ensure(all(type(row[k]) is int and row[k] >= 0 for k in names), "bad counts")


def _loss(values, n):
    ensure(
        type(values) is list
        and len(values) == 3
        and all(type(v) is int and 0 <= v <= n * SCALE for v in values),
        "invalid Brier sums",
    )
    y, square, cross = values
    value = y + square - 2 * cross
    ensure(
        cross <= y and cross**2 <= square * y + 2 * n * SCALE and -2 <= value <= n * SCALE + 2,
        "impossible Brier score",
    )
    return min(max(0, value), n * SCALE)


def _read_wave(w):
    names = ["population", "absent", "empty", "n", "items", "misses", "classes", "cold", "positive"]
    _counts(w, names)
    n = w["n"]
    d = n * SCALE
    classes = w["classes"]
    ensure(
        w["population"] == w["absent"] + w["empty"] + n
        and n <= w["items"] <= 4 * n
        and w["misses"] <= w["items"]
        and w["cold"] <= n
        and w["positive"] <= classes <= n
        and bool(classes) == bool(n),
        "inconsistent counts",
    )
    _counts(w["weights"], WEIGHTS)
    ensure(set(w["weights"]) == set(WEIGHTS) and sum(w["weights"].values()) == n, "weight counts")
    values = w["moments"]
    ensure(
        set(values) == set(METHODS)
        and len({row[0] for row in values.values()}) == 1
        and values["zero"][1:] == [0, 0],
        "different targets",
    )
    sums = {k: _loss(values[k], n) for k in METHODS}
    for count, total in ((w["misses"], sums["zero"]), (w["items"] - w["misses"], d - sums["zero"])):
        ensure(
            count * SCALE <= 4 * (total + 1) and total <= count * SCALE + 1,
            "mean inconsistent with item count",
        )
    ensure(
        type(w["class_sum"]) is int
        and (w["positive"] - classes) * SCALE <= w["class_sum"] <= w["positive"] * SCALE,
        "bad class sum",
    )
    delta = sums["context"] - sums["memory"]
    drops = w["deletion"]
    if classes >= 2:
        ensure(
            type(drops) is list
            and len(drops) == 2
            and all(type(x) is int for x in drops)
            and -SCALE <= drops[0] <= drops[1] <= SCALE
            and drops[0] * n - 5 * n <= delta <= drops[1] * n + 5 * n,
            "deletion range",
        )
    else:
        ensure(drops is None, "no deletion possible")
        ensure(abs(w["class_sum"] * n - delta) <= n + 4, "inconsistent class sum")
    return {
        **{k: w[k] for k in names},
        "weights": w["weights"],
        **{k: _ratio(v, d) for k, v in sums.items()},
        "delta": _ratio(delta, d),
        "balanced": _ratio(w["class_sum"], classes * SCALE),
        "min_drop": _ratio(drops[0], SCALE) if drops else None,
        "max_drop": _ratio(drops[1], SCALE) if drops else None,
    }


def _read_pairs(row):
    _counts(row, ("n", "groups", "pairs", "hits", "uniform", "oracle", "peer_cross"))
    n, g = row["n"], row["groups"]
    # Convexity of k*(k-1)/2 gives bounds for groups of at least two.
    small, extras = divmod(n, g or 1)
    largest = n - 2 * g + 2 if g else 0
    low = g * small * (small - 1) // 2 + extras * small
    high = g - 1 + largest * (largest - 1) // 2 if g else 0
    ensure(
        bool(g) == bool(n) and 2 * g <= n and low <= row["pairs"] <= high,
        "impossible match counts",
    )
    ensure(max(row["hits"], row["uniform"]) <= row["oracle"] <= g * SCALE, "excess checks")
    ensure(row["own"][0] == row["context"][0], "matched targets differ")
    own = _loss(row["own"], n)
    ensure(
        row["oracle"] <= row["own"][0]
        and 2 * row["uniform"] - 2 <= row["own"][0] <= largest * (row["uniform"] + 1),
        "inconsistent group outcomes",
    )
    borrowed = _loss(row["own"][:2] + [row["peer_cross"]], n)
    return {
        **{k: row[k] for k in ("n", "groups", "pairs")},
        "own": _ratio(own, n * SCALE),
        "context": _ratio(_loss(row["context"], n), n * SCALE),
        "borrowed": _ratio(borrowed, n * SCALE),
        "delta": _ratio(borrowed - own, n * SCALE),
        **{k: _ratio(row[k], SCALE) for k in ("hits", "uniform", "oracle")},
    }


def _pool(rows, exact, approx):
    total, *parts = rows
    for key in exact:
        ensure(total[key] == sum(p[key] for p in parts), "pooled count differs")
    for key in approx:
        ensure(abs(total[key] - sum(p[key] for p in parts)) <= 2, "pooled sum differs")


def summarize(data):
    names = ("pooled", *ARMS)
    ensure(set(data) == set(names), "unknown arm")
    out = {}
    for key, arm in data.items():
        rounds = arm["rounds"]
        ensure(
            set(rounds) == {"2", "3", "4"} and len({w["population"] for w in rounds.values()}) == 1,
            "session mismatch",
        )
        out[key] = {
            "rounds": {s: _read_wave(w) for s, w in rounds.items()},
            **{m: _read_pairs(arm[m]) for m in ("strict", "relaxed")},
        }
        strict, relaxed = arm["strict"], arm["relaxed"]
        last = rounds["4"]
        ensure(
            strict["n"] <= relaxed["n"] <= last["n"] - last["cold"]
            and strict["pairs"] <= relaxed["pairs"],
            "match sets differ",
        )
        ensure(
            rounds["2"]["weights"]["context"] == rounds["2"]["n"]
            and rounds["2"]["moments"]["context"] == rounds["2"]["moments"]["tuned"]
            and rounds["2"]["moments"]["recent"] == rounds["2"]["moments"]["memory"],
            "invalid first update",
        )
    for s in ("2", "3", "4"):
        rows = [data[k]["rounds"][s] for k in names]
        _pool(
            rows,
            [
                "population",
                "absent",
                "empty",
                "n",
                "items",
                "misses",
                "classes",
                "cold",
                "positive",
            ],
            ["class_sum"],
        )
        _pool([w["weights"] for w in rows], WEIGHTS, [])
        for method in METHODS:
            _pool([w["moments"][method] for w in rows], [], range(3))
    for m in ("strict", "relaxed"):
        rows = [data[k][m] for k in names]
        _pool(rows, ("n", "groups", "pairs"), ("peer_cross", "hits", "uniform", "oracle"))
        for part in ("own", "context"):
            _pool([r[part] for r in rows], [], range(3))
    return out


def passed(view):
    ensure(set(view) == {"pooled", *ARMS}, "missing arm")

    def positive(x):
        return x is not None and x > 0

    return {
        "consistent_memory": all(positive(row["rounds"]["4"]["delta"]) for row in view.values()),
        "consistent_personal": all(positive(row["strict"]["delta"]) for row in view.values()),
        "consistent_checks": all(
            row["strict"]["hits"] > row["strict"]["uniform"] for row in view.values()
        ),
    }
