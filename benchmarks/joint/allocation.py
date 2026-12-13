"""Compare invitation rules at the same per-task budget on aggregate counts."""

from collections import Counter
from fractions import Fraction
from math import ceil

_ARMS = ("L0", "L1", "H0", "H1")
_RATES = ("priority", "random", "none", "all", "diff")
_POSITIVE = ("L1", "H0")


def _validate(cells):
    if type(cells) is not dict or not cells:
        raise ValueError("expected at least one supported task")
    for task, cell in cells.items():
        if type(task) is not str or not task.strip() or not task.isprintable():
            raise ValueError("invalid task name")
        if (
            type(cell) is not dict
            or any(type(k) is not str for k in cell)
            or set(cell) != set(_ARMS)
        ):
            raise ValueError("expected both assigned arms in both prior-grade groups")
        for pair in cell.values():
            if type(pair) is not list or len(pair) != 2:
                raise ValueError("expected [count, successes]")
            count, successes = pair
            if (
                type(count) is not int
                or type(successes) is not int
                or not 0 <= successes <= count
                or count == 0
            ):
                raise ValueError("expected positive integer count and feasible successes")


def _display(value):
    return float(round(value, 10))


def _task(cell):
    n = sum(count for count, _ in cell.values())
    invites = cell["L0"][0] + cell["L1"][0]
    p = Fraction(invites, n)
    rate = {arm: Fraction(hits, count) for arm, (count, hits) in cell.items()}
    priority = p * rate["L1"] + (1 - p) * rate["H0"]
    none = p * rate["L0"] + (1 - p) * rate["H0"]
    all_invited = p * rate["L1"] + (1 - p) * rate["H1"]
    random = p * all_invited + (1 - p) * none

    def contrast(r):
        gap = (r["L1"] - r["L0"]) - (r["H1"] - r["H0"])
        return p * (1 - p) * gap

    if priority - random != contrast(rate):
        raise RuntimeError("inconsistent allocation contrast")
    # The two pseudo-observations affect only rates. Neither arm sizes nor
    # invitation budgets are recomputed with the artificial counts.
    smooth = {arm: Fraction(hits + 1, count + 2) for arm, (count, hits) in cell.items()}
    return {
        "n": n,
        "invitations": invites,
        "priority": priority,
        "random": random,
        "none": none,
        "all": all_invited,
        "diff": priority - random,
        "smoothed_diff": contrast(smooth),
    }


def _flips(cells, tasks, total, diff):
    """Return the signed contrasts immediately before and after losing the strict sign."""
    if not diff:
        return {"minimum": 0, "before": 0.0, "after": 0.0}
    sign = 1 if diff > 0 else -1
    available = Counter()
    for name, cell in cells.items():
        n, low = tasks[name]["n"], tasks[name]["invitations"]
        factor = Fraction(low * (n - low), total * n)
        for arm, (count, hits) in cell.items():
            # An extra hit raises the contrast for L1 and H0, lowers it for L0 and H1.
            remove_hit = (arm in _POSITIVE) == (diff > 0)
            available[factor / count] += hits if remove_hit else count - hits

    # Independent toggles have fixed sizes. At any given budget the largest
    # opposing changes produce the greatest possible move toward zero.
    remaining = abs(diff)
    used = 0
    for change, count in sorted(available.items(), reverse=True):
        needed = ceil(remaining / change)
        if needed <= count:
            after = remaining - change * needed
            before = after + change
            if not after <= 0 < before:
                raise RuntimeError("invalid crossing")
            return {
                "minimum": used + needed,
                "before": _display(sign * before),
                "after": _display(sign * after),
            }
        remaining -= change * count
        used += count
    raise RuntimeError("zero contrast is always attainable by assigning all outcomes zero")


def score(cells: dict) -> dict:
    """Score fully supported task cells of L0, L1, H0, H1 [count, successes] lists.

    L and H denote prior grade below four and at least four. The digit denotes
    assignment to control (0) or encouragement (1). Rates use the original pooled
    task headcounts. Only the returned presentation numbers are rounded.
    """
    _validate(cells)
    tasks = {name: _task(cells[name]) for name in sorted(cells)}
    total = sum(t["n"] for t in tasks.values())
    totals = {k: sum(t["n"] * t[k] for t in tasks.values()) for k in (*_RATES, "smoothed_diff")}
    diff = totals["diff"] / total
    consistent = len(tasks) > 1 and diff > 0
    details = {}
    for name, t in tasks.items():
        omitted = None
        if t["n"] < total:
            contrast = (totals["diff"] - t["n"] * t["diff"]) / (total - t["n"])
            consistent = consistent and contrast > 0
            omitted = _display(contrast)
        details[name] = {
            "n": t["n"],
            "invitations": t["invitations"],
            **{k: _display(t[k]) for k in _RATES},
            "omitted_diff": omitted,
        }
    return {
        "n": total,
        "invitations": sum(t["invitations"] for t in tasks.values()),
        "smallest": min(count for cell in cells.values() for count, _ in cell.values()),
        **{k: _display(value / total) for k, value in totals.items()},
        "consistent": consistent,
        "tasks": details,
        "flips": _flips(cells, tasks, total, diff),
    }
