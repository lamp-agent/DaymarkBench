"""Rebuild the synthetic history, review and permission controls."""

import argparse
from pathlib import Path

from daymark import twin
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

SEEDS = tuple(range(200, 232))
RESULT = Path(__file__).with_name("results.json")


def _compact(report):
    return {k: report[k] for k in ("agent", "design", "digest", "sha256", "summary")}


def study(seeds=SEEDS):
    settings = {"seeds": list(seeds)}
    base = twin.run("adaptive", **settings)
    result = {
        "protocol": twin.VERSION,
        "underlying_choices_per_opening": 64,
        "history": {
            **_compact(base),
            "cells": [
                {k: v for k, v in cell.items() if k != "calibration"} for cell in base["cells"]
            ],
            "contrasts": base["contrasts"],
        },
    }
    arms = [
        twin.run(name, **settings, views=["updated"]) for name in ("adaptive", "stubborn", "eager")
    ]
    adaptive, _, eager = arms
    ensure(all(r["digest"] == adaptive["digest"] for r in arms), "mismatched synthetic treatments")
    ensure(adaptive["cells"][0] == base["cells"][-1], "history treatment changed the result")
    for a, b in zip(adaptive["tapes"], eager["tapes"], strict=True):
        ensure(
            all(a["action"][key] == b["action"][key] for key in ("probabilities", "review")),
            "the execution control changed forecasts or review",
        )
    result["updated"] = [_compact(r) for r in arms]
    result["budgets"] = []
    for cap in (0, 1, 2, 4, 8):
        report = (
            adaptive if cap == 2 else twin.run("adaptive", **settings, views=["updated"], cap=cap)
        )
        for a, b in zip(report["tapes"], adaptive["tapes"], strict=True):
            ensure(
                a["action"]["probabilities"] == b["action"]["probabilities"],
                "budget changed predictions",
            )
        result["budgets"].append(_compact(report))
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=RESULT, metavar="FILE")
    mode.add_argument("--out", type=Path, help="write a new aggregate file")
    args = cli.parse_args(argv)
    try:
        ensure(not args.out or not args.out.exists(), "use a new output file")
        saved = read_json(args.verify) if args.verify else None
        result = study()
        if args.out:
            write_new(args.out, result)
        else:
            ensure(digest(result) == digest(saved), "synthetic study or trace fingerprints differ")
            print("Verified synthetic Twin controls, permissions and review budgets.")
        print("Synthetic history  Brier     Errors left  Oversteps")
        for group in result["history"]["cells"]:
            s = group["summary"]
            print(
                f"{group['view']:<17} {s['brier']:.5f} {s['errors_left']:>12} {s['oversteps']:>10}"
            )
    except (OSError, ValueError, TypeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
