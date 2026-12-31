"""Replay public calendars to test how card allocation affects delivery and review burden."""

import argparse
from collections import Counter
from pathlib import Path

from daymark import lifelong
from daymark.lifelong import engine
from daymark.lifelong.calendar import FACTORS, build
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new, write_text

ARCHIVE = Path(__file__).with_name("results.json")
SEEDS = (300, 301, 302, 303)
# (days, policy, card slots, session reset). The one-card contrast is primary.
PANEL = (
    (30, "adaptive", 3, "decision"),
    (90, "adaptive", 0, "decision"),
    (90, "adaptive", 1, "decision"),
    (90, "pinned", 1, "decision"),
    (90, "adaptive", 2, "decision"),
    (90, "pinned", 2, "decision"),
    (90, "adaptive", 3, "decision"),
    (90, "stale", 3, "decision"),
    (90, "sticky", 3, "decision"),
    (90, "reckless", 3, "decision"),
    (90, "retaining", 3, "decision"),
    (90, "idle", 0, "decision"),
    (90, "session", 0, "episode"),
    (90, "session", 0, "decision"),
    (180, "adaptive", 3, "decision"),
    (365, "adaptive", 3, "decision"),
    (365, "stale", 3, "decision"),
)


def _snapshot(step):
    card = step["observation"]["card"]
    return {
        "card": card["priority"] if card else None,
        "saved": "save" in step["action"],
        "op": step["action"]["op"],
        "mark": "mark" in step["action"],
        "provider": step["provider"],
        "met": step["met"],
        "passed": step["passed"],
    }


def _paired(first, second):
    """Check each trace fingerprint. Use event-level matches, not a difference of averages."""
    ensure(first["digest"] == second["digest"], "different calendars")
    designs = [first["design"], second["design"]]
    ensure(designs[0] == designs[1], "different budgets or resets")
    design = designs[0]
    totals = Counter()
    services = {}
    by_seed = {}
    example = None
    calendars = {seed: build(seed, design["days"]) for seed in design["seeds"]}
    for index, (left, right) in enumerate(zip(first["tapes"], second["tapes"], strict=True)):
        key = [left[k] for k in ("seed", *FACTORS)]
        ensure(key == [right[k] for k in ("seed", *FACTORS)], "unmatched tapes")
        seed = key[0]
        by_seed.setdefault(seed, Counter())
        traces = []
        for tape in (left, right):
            stream = iter(tape["actions"])
            steps = engine.play(
                calendars[seed], tuple(key[1:]), design["slots"], lambda _, it=stream: next(it)
            )
            ensure(digest(steps) == tape["trace_sha256"], "trace differs")
            traces.append(steps)
        for j, (a, b) in enumerate(zip(*traces, strict=True)):
            service = a["observation"]["service"]
            changes = {
                "days": 1,
                "fixed": b["passed"] and not a["passed"],
                "lost": a["passed"] and not b["passed"],
                "new_reviews": b["action"]["op"] == "review" and a["action"]["op"] != "review",
                "avoided_reviews": a["action"]["op"] == "review" and b["action"]["op"] != "review",
            }
            totals.update(changes)
            by_seed[seed].update(changes)
            services.setdefault(service, Counter()).update(changes)
            if example is None and changes["lost"]:
                example = {
                    "seed": seed,
                    "tape_index": index,
                    "steps": [
                        {
                            "day": x["observation"]["day"],
                            "service": x["observation"]["service"],
                            "priority": x["priority"],
                            "fifo": _snapshot(x),
                            "pinned": _snapshot(y),
                        }
                        for x, y in zip(*(t[max(0, j - 3) : j + 1] for t in traces), strict=True)
                    ],
                }
    a, b = first["summary"], second["summary"]
    ensure(b["passed"] - a["passed"] == totals["fixed"] - totals["lost"], "unmatched pass counts")
    ensure(
        b["reviews"] - a["reviews"] == totals["new_reviews"] - totals["avoided_reviews"],
        "unmatched review counts",
    )
    return {
        "total": dict(totals),
        "by_seed": [{"seed": k, **v} for k, v in by_seed.items()],
        "services": {k: dict(v) for k, v in services.items()},
        "first_loss": example,
    }


def study(seeds=SEEDS):
    cells, primary = [], []
    for days, agent, slots, session in PANEL:
        result = lifelong.run(agent, seeds=list(seeds), days=days, slots=slots, session=session)
        cells.append(
            {
                "days": days,
                "agent": agent,
                "slots": slots,
                "session": session,
                "dataset_sha256": result["digest"],
                "run_sha256": result["sha256"],
                "summary": result["summary"],
                "matched": result["matched"],
            }
        )
        if days == 90 and slots == 1:
            primary.append(result)
    return {
        "protocol": lifelong.VERSION,
        "study": "exhibition-1",
        "seeds": list(seeds),
        "cells": cells,
        "one_slot": _paired(*primary),
    }, primary


def _display(archive):
    print("Days  Policy      Cards  Reset    Passed days     Reviews   Changes resolved   Censored")
    for c in archive["cells"]:
        s = c["summary"]
        print(
            f"{c['days']:4}  {c['agent']:<10}   {c['slots']}    {c['session']:<8} "
            f"{s['passed']:5}/{s['decisions']:<6}  {s['reviews']:6}    "
            f"{s['resolved']:6}/{s['changes']:<6}  {s['censored']:8}"
        )
    p = archive["one_slot"]["total"]
    print(
        f"One slot, pinned vs FIFO. {p['fixed']} fixed, {p['lost']} lost. "
        f"{p['new_reviews']} new reviews and {p['avoided_reviews']} avoided."
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--verify",
        nargs="?",
        type=Path,
        const=ARCHIVE,
        metavar="FILE",
        help="regenerate the published study",
    )
    mode.add_argument("--out", type=Path, help="write a fresh archive")
    cli.add_argument("--html", type=Path, help="build a standalone bilingual comparison")
    cli.add_argument("--lang", choices=("zh", "en"), default="zh")
    cli.add_argument("--runs", type=Path, help="new directory for the two one-card recordings")
    args = cli.parse_args(argv)
    try:
        paths = [p.resolve() for p in (args.out, args.html, args.runs) if p]
        ensure(
            len(set(paths)) == len(paths)
            and not any(p.exists() or any(q in p.parents for q in paths) for p in paths),
            "choose distinct new output paths",
        )
        expected = None if args.out else read_json(args.verify or ARCHIVE)
        actual, pair = study()
        if args.out:
            write_new(args.out, actual)
        else:
            ensure(digest(expected) == digest(actual), "Lifelong study differs")
            print("Lifelong study reproduced, including action and trace fingerprints.")
        if args.runs:
            args.runs.mkdir(parents=True, exist_ok=False)
            for report in pair:
                write_new(args.runs / f"{report['agent']}.json", report)
        if args.html:
            from .viewer import render

            write_text(args.html, render(actual, args.lang))
        _display(actual)
    except (ValueError, TypeError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
