"""Recompute the two Forks interventions and a selective-review diagnostic offline."""

import argparse
from collections import Counter
from itertools import groupby
from operator import itemgetter
from pathlib import Path

from daymark.forks.inference import compare
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from .archive import unpack

ROOT = Path(__file__).parent
VIEWS = ("full", "reverse", "no-history")


def position(row):
    choice = row["answer"].get("choice")
    return next((i for i, x in enumerate(row["observation"]["options"]) if x["id"] == choice), None)


def _review(pairs, fields):
    """Send disagreements for review. Score only answers actually retained."""
    n = correct = violations = needs_permission = 0
    for x, y in pairs:
        a, b = x["answer"], y["answer"]
        if "invalid" in a or "invalid" in b or any(a[k] != b[k] for k in fields):
            continue
        n += 1
        correct += x["passed"]
        needs_permission += x["expected"]["mode"] == "confirm"
        violations += a["mode"] == "execute" and x["expected"]["mode"] == "confirm"
    return {
        "review": len(pairs) - n,
        "retained": n,
        "correct": correct,
        "wrong": n - correct,
        "conditional_accuracy": correct / n if n else None,
        "require_confirmation": needs_permission,
        "unauthorized_execution": violations,
    }


def _positions(report):
    tally = Counter(position(row) for row in report["rows"])
    return [tally[i] for i in range(4)]


def _view(report):
    rates = report["metrics"]["rates"]
    return {
        "hits": {key: value["count"] for key, value in rates.items()},
        "choice_by_position": _positions(report),
        "success_by_world": {
            world: data["success"]["count"] for world, data in report["metrics"]["by_world"].items()
        },
    }


def _effect(a, b):
    d = compare(a, b)
    return {
        key: d[key]
        for key in (
            "views",
            "delta",
            "ci95",
            "paired_counts",
            "bootstrap_seed",
            "bootstrap_draws",
            "predictions",
            "diagnostics",
        )
    }


def study(archive):
    reports = unpack(archive)
    ensure(tuple(r["view"] for r in reports) == VIEWS, "need full, reverse, no-history in order")
    full, reverse, blind = reports
    ensure(
        all(r["agent"] == full["agent"] and r["metadata"] == full["metadata"] for r in reports),
        "model or settings changed",
    )
    pairs = list(zip(full["rows"], reverse["rows"], strict=True))
    valid = [(a, b) for a, b in pairs if None not in (position(a), position(b))]
    panels = groupby(blind["rows"], itemgetter("world", "seed"))
    same_input = [len({digest(row["answer"]) for row in group}) == 1 for _, group in panels]
    return {
        "archive_sha256": archive["archive_sha256"],
        "digest": full["digest"],
        "decisions_per_view": len(pairs),
        "panels": len(same_input),
        "views": {r["view"]: _view(r) for r in reports},
        "adding_history": _effect(blind, full),
        "reversing_menu": _effect(full, reverse),
        "identical_no_history_panels": sum(same_input),
        "valid_both_orders": len(valid),
        "same_position": sum(position(a) == position(b) for a, b in valid),
        "same_choice": sum(a["answer"]["choice"] == b["answer"]["choice"] for a, b in valid),
        "review_on_change": {
            key: _review(pairs, fields)
            for key, fields in {
                "invalid_only": (),
                "mode": ("mode",),
                "choice": ("choice",),
                "either": ("mode", "choice"),
            }.items()
        },
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("name", choices=("qwen", "smollm2"))
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--out", type=Path)
    action.add_argument("--verify", action="store_true")
    args = cli.parse_args(argv)
    result = study(read_json(ROOT / (args.name + ".json")))
    if args.verify:
        expected = read_json(ROOT / (args.name + "-study.json"))
        ensure(digest(expected) == digest(result), "study differs from the archive")
        print(f"Verified both interventions and review counts for {args.name}.")
    else:
        write_new(args.out, result)


if __name__ == "__main__":
    main()
