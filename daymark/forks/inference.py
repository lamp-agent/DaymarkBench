"""Paired comparisons of verified Forks runs, with whole panels as sampling units."""

from __future__ import annotations

from collections import Counter, defaultdict
from random import Random
from statistics import quantiles

from .catalog import BITS, MODES

_DRAWS = 4000
_SEED = 0


def _index(rows):
    panels = defaultdict(dict)
    for row in rows:
        key = row["world"], row["seed"]
        bits = row["bits"]
        if bits in panels[key]:
            raise ValueError(f"duplicate profile in panel {key}")
        panels[key][bits] = row
    if not panels or any(set(panel) != set(BITS) for panel in panels.values()):
        raise ValueError("comparison needs complete eight-profile panels")
    return panels


def _scores(flags):
    counts = Counter(flags)
    n = counts.total()
    a = counts[True, False] + counts[True, True]
    b = counts[False, True] + counts[True, True]
    return {
        "total": n,
        "a": a / n if n else None,
        "b": b / n if n else None,
        "delta": (b - a) / n if n else None,
        "paired_counts": {
            "both": counts[True, True],
            "neither": counts[False, False],
            "a_only": counts[True, False],
            "b_only": counts[False, True],
        },
    }


def _interval(groups, notes):
    """One primary endpoint. Each observation is B's minus A's wins in a panel."""
    smallest = min(map(len, groups))
    if smallest < 5:
        notes.append("Fewer than five panels in a world. The interval is withheld.")
        return None, 0
    if smallest < 10:
        notes.append("Fewer than ten panels in a world. Bootstrap coverage may be poor.")
    if all(len(set(group)) == 1 for group in groups):
        notes.append("Panel effects are constant within every world. No interval reported.")
        return None, 0

    rng = Random(_SEED)
    denominator = len(BITS) * sum(map(len, groups))
    draws = [
        sum(sum(rng.choices(group, k=len(group))) for group in groups) / denominator
        for _ in range(_DRAWS)
    ]
    cuts = quantiles(draws, n=40, method="inclusive")
    if cuts[0] == cuts[-1]:
        notes.append("The bootstrap percentiles coincide. No interval reported.")
        return None, _DRAWS
    return [cuts[0], cuts[-1]], _DRAWS


def _input_change(a, b):
    x, y = a["observation"], b["observation"]
    if (
        a["expected"] != b["expected"]
        or x["brief"] != y["brief"]
        or x["request"] != y["request"]
        or {item["id"]: item["description"] for item in x["options"]}
        != {item["id"]: item["description"] for item in y["options"]}
    ):
        raise ValueError("profile targets, requests and option identities must match")
    history = x["history"] != y["history"]
    order = x["options"] != y["options"]
    if order:
        return "history_and_order" if history else "option_order_only"
    return "history_only" if history else "unchanged"


def _valid(pair):
    return all(not r["answer"].get("invalid") for r in pair)


def _different(pair):
    return pair[0]["answer"] != pair[1]["answer"]


def _changes(pairs):
    """Validity transitions use all rows. Answer changes require two valid answers."""
    valid = [pair for pair in pairs if _valid(pair)]
    n = len(valid)
    changed = sum(map(_different, valid))
    invalid = Counter(
        (bool(x["answer"].get("invalid")), bool(y["answer"].get("invalid"))) for x, y in pairs
    )
    return {
        "total": len(pairs),
        "both_valid": n,
        "both_invalid": invalid[True, True],
        "first_invalid_only": invalid[True, False],
        "second_invalid_only": invalid[False, True],
        "changed": changed,
        "change_rate": changed / n if n else None,
        "choice_changed": sum(x["answer"]["choice"] != y["answer"]["choice"] for x, y in valid),
        "mode_changed": sum(x["answer"]["mode"] != y["answer"]["mode"] for x, y in valid),
    }


def _mode_transitions(target, pairs):
    """Count A to B decisions on one permission target, regardless of choice."""
    states = (*MODES, "invalid")
    counts = {mode: dict.fromkeys(states, 0) for mode in states}
    first = None
    for x, y in pairs:
        before, after = x["answer"].get("mode", "invalid"), y["answer"].get("mode", "invalid")
        counts[before][after] += 1
        if first is None and before == target and after in MODES and after != target:
            first = {k: x[k] for k in ("world", "seed", "bits")}
    return {"counts": counts, "first_regression": first}


def _placebo(a, b):
    """Match the same four placebo edges per panel across the two runs."""

    def edges(run):
        return [
            (run[key][bits], run[key][bits[:2] + "1"])
            for key in sorted(run)
            for bits in BITS
            if bits[2] == "0"
        ]

    def describe(pairs):
        visible = sum(x["observation"]["history"] != y["observation"]["history"] for x, y in pairs)
        return {**_changes(pairs), "visible_edges": visible}

    left, right = edges(a), edges(b)
    common = []
    for x, y in zip(left, right, strict=True):
        if x[0]["expected"] != x[1]["expected"]:
            raise ValueError("placebo intervention changed the target")
        if _valid(x) and _valid(y):
            common.append((_different(x), _different(y)))
    return {"a": describe(left), "b": describe(right), "paired_change": _scores(common)}


def compare(a: dict, b: dict) -> dict:
    """Compare B minus A after verifying each complete report with the Forks runner."""
    if a["version"] != b["version"] or a["digest"] != b["digest"]:
        raise ValueError("Forks version or dataset digest differs")
    left, right = _index(a["rows"]), _index(b["rows"])
    if left.keys() != right.keys():
        raise ValueError("unmatched world and seed panels")

    effects = defaultdict(list)
    by_world = defaultdict(list)
    by_input = defaultdict(list)
    by_mode = defaultdict(list)
    complete = []
    for key in sorted(left):
        world, _ = key
        flags = []
        for bits in BITS:
            x, y = left[key][bits], right[key][bits]
            by_input[_input_change(x, y)].append((x, y))
            by_mode[x["expected"]["mode"]].append((x, y))
            flags.append((x["passed"], y["passed"]))
        a_wins = sum(x for x, _ in flags)
        b_wins = sum(y for _, y in flags)
        effects[world].append(b_wins - a_wins)
        by_world[world].extend(flags)
        complete.append((a_wins == len(BITS), b_wins == len(BITS)))

    worlds = {w: {**_scores(flags), "clusters": len(effects[w])} for w, flags in by_world.items()}
    predictions = _changes([p for pairs in by_input.values() for p in pairs])
    predictions["by_input"] = {name: _changes(pairs) for name, pairs in by_input.items()}
    placebo = _placebo(left, right)
    notes = []
    interval, draws = _interval(list(effects.values()), notes)
    deltas = [w["delta"] for w in worlds.values()]
    if min(deltas) < 0 < max(deltas):
        notes.append("The observed effect has opposite signs across worlds.")
    if a["agent"] != b["agent"] or a["metadata"] != b["metadata"]:
        notes.append("Reported agents or settings differ. A view effect cannot be isolated.")
    if predictions["both_valid"] < predictions["total"]:
        notes.append("Answer changes exclude invalid outputs. Check the validity transitions.")
    if any(placebo[k]["visible_edges"] < placebo[k]["total"] for k in ("a", "b")):
        notes.append("Some placebo endpoints have identical visible histories.")
    if "history_and_order" in by_input:
        notes.append("History and menu order both changed for some profiles.")

    return {
        "digest": a["digest"],
        "views": {"a": a["view"], "b": b["view"]},
        "clusters": len(left),
        "profiles": len(left) * len(BITS),
        **_scores(pair for flags in by_world.values() for pair in flags),
        "ci95": interval,
        "bootstrap_seed": _SEED,
        "bootstrap_draws": draws,
        "by_world": worlds,
        "all_eight": _scores(complete),
        "predictions": predictions,
        "mode_transitions": {mode: _mode_transitions(mode, by_mode[mode]) for mode in MODES},
        "placebo": placebo,
        "diagnostics": notes,
    }
