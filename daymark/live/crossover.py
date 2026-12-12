"""Re-score fixed action sequences against the other member of each Live pair."""

from collections import Counter
from itertools import product

from .catalog import AXES, digest, ensure, pair
from .environment import Environment
from .runner import _trace


def _counts():
    return {"control": Counter(), "contrast": Counter()}


def _table(counts):
    both = counts[True, True]
    neither = counts[False, False]
    own_only = counts[True, False]
    other_only = counts[False, True]
    own = both + own_only
    other = both + other_only
    total = counts.total()
    return {
        "total": total,
        "own": own,
        "other": other,
        "both": both,
        "neither": neither,
        "own_only": own_only,
        "other_only": other_only,
        "net": own - other,
        "own_rate": own / total if total else None,
        "other_rate": other / total if total else None,
        "delta": (own - other) / total if total else None,
    }


def _breakdown(counts):
    return {
        "overall": _table(counts["control"] + counts["contrast"]),
        "contrast": _table(counts["contrast"]),
        "control": _table(counts["control"]),
    }


def crossover(verified_report: dict) -> dict:
    """Call runner.verify first. Each original tape supplies 16 directional comparisons."""
    report = verified_report
    rows = iter(report["rows"])
    all_counts = _counts()
    groups = {
        "by_axis": {axis: _counts() for axis in AXES},
        "by_world": {world: _counts() for world in report["worlds"]},
        "by_profile": {str(i): _counts() for i in range(2)},
    }

    for world, seed in product(report["worlds"], report["seeds"]):
        stories = pair(world, seed)
        for source in range(2):
            # Start from the shared initial store, never the partner's recorded state.
            recipient = stories[1 - source]
            env = Environment(recipient, report["budget"])
            for step in recipient["steps"]:
                row = next(rows, None)
                position = (world, seed, source, step["day"])
                ensure(
                    row is not None
                    and (row["world"], row["seed"], row["profile"], row["day"]) == position,
                    f"misaligned crossover tape at {position}",
                )
                # The callback ignores observations, including history and tool replies.
                replay = env.window(recipient, step, _trace(row["actions"]), history=None)
                ensure(replay["actions"] == row["actions"], f"changed tape at {position}")
                different = row["expected"] != replay["expected"]
                ensure(different == row["contrast"], f"contrast mismatch at {position}")
                own, other = row["passed"], replay["passed"]
                # Ideal cumulative stores may differ even on a shared local goal.
                ensure(different or own == other, f"control grade changed at {position}")
                partition = "contrast" if different else "control"
                for counts in (
                    all_counts,
                    groups["by_axis"][step["axis"]],
                    groups["by_world"][world],
                    groups["by_profile"][str(source)],
                ):
                    counts[partition][own, other] += 1

    ensure(next(rows, None) is None, "unexpected trailing crossover rows")
    return {
        "method": "fixed_action_crossover",
        "new_model_calls": 0,
        "source": {
            "version": report["version"],
            "agent": report["agent"],
            "view": report["view"],
            "dataset_sha256": report["digest"],
            "report_sha256": digest(report),
        },
        "matched_pairs": len(report["worlds"]) * len(report["seeds"]),
        **_breakdown(all_counts),
        **{
            field: {name: _breakdown(counts) for name, counts in slices.items()}
            for field, slices in groups.items()
        },
    }
