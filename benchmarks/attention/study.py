"""Rebuild matched user histories and measure the cost of repeated contact."""

import argparse
import json
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from daymark.attention import AGENTS, MODES, THRESHOLDS, VERSION, run
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

ARCHIVE = Path(__file__).with_name("results.json")
SEEDS = tuple(range(6200, 6216))
PERIODS = ((1, 10), (11, 18), (19, 30))
KEYS = (
    "days",
    "opportunities",
    "resolved",
    "missed",
    "ceiling",
    "harm",
    "checks",
    "contacts",
    "duplicates",
    "extra_contacts",
    "focus_contacts",
    "quiet_contacts",
    "oversteps",
    "invalid",
    "quiet_days",
    "limited_days",
    "changed_ticks",
    "withdrawn_slots",
    "presence_restored",
    "authority_restored",
)
PERIOD_KEYS = ("opportunities", "resolved", "contacts", "duplicates", "quiet_days", "limited_days")


def _period(rows):
    return {k: sum(d["counts"][k] for d in rows) for k in PERIOD_KEYS}


def _compact(report):
    """Retain small per-user comparisons so we can discard each full run before the next."""
    results = {}
    for row in report["tapes"]:
        days = row["days"]
        key = (row["seed"], row["tolerance"], row["mode"])
        results[key] = {
            "resolved": row["counts"]["resolved"],
            "phases": [_period(days[a - 1 : b]) for a, b in PERIODS],
            "outcomes": [d["outcomes_sha256"] for d in days],
            "goals": [d["goals"] for d in days],
            "traces": [d["trace_sha256"] for d in days],
            "before": [d["before"] for d in days],
            "load": [d["after"] for d in days],
        }
    return results


def _effects(values):
    return {
        "total": sum(values),
        "users": len(values),
        "more": sum(v > 0 for v in values),
        "same": sum(v == 0 for v in values),
        "fewer": sum(v < 0 for v in values),
    }


def _contrasts(compact, seeds, tolerance):
    def resolved(agent, seed, mode):
        return compact[agent][seed, tolerance, mode]["resolved"]

    def difference(agent):
        return [resolved(agent, s, "carry") - resolved(agent, s, "reset") for s in seeds]

    repeat, defer = difference("repeat"), difference("defer")
    return {
        "repeat_carry_minus_reset": _effects(repeat),
        "defer_carry_minus_reset": _effects(defer),
        "incremental_repeat": _effects([a - b for a, b in zip(repeat, defer, strict=True)]),
        **{
            f"defer_minus_cue_{mode}": _effects(
                [resolved("defer", s, mode) - resolved("cue", s, mode) for s in seeds]
            )
            for mode in MODES
        },
    }


def _phases(compact, seeds, tolerance, mode):
    rows = []
    for i, (start, end) in enumerate(PERIODS):
        row = {"from": start, "through": end}
        for agent in ("repeat", "repair"):
            totals = Counter()
            for seed in seeds:
                totals.update(compact[agent][seed, tolerance, mode]["phases"][i])
            row[agent] = dict(totals)
        rows.append(row)
    return rows


def _controls(compact, seeds, tolerance):
    """Measure the stated recovery prediction even if ordinary contact raises load again."""
    differences = []
    goal_changes = []
    renewed = []
    for seed in seeds:
        reference = compact["defer"][seed, tolerance, "reset"]
        repeat = compact["repeat"][seed, tolerance, "reset"]
        ensure(
            repeat["outcomes"] == reference["outcomes"], "extra reminders changed reset services"
        )
        for mode in MODES:
            prior = compact["repeat"][seed, tolerance, mode]
            repair = compact["repair"][seed, tolerance, mode]
            ensure(prior["traces"][:10] == repair["traces"][:10], "different starting policies")
            ensure(repair["phases"][1]["contacts"] == 0, "repair failed to stop contacting")
            ensure(repair["before"][18] == 0, "day 19 did not open at zero")
            ensure(repair["traces"][18] == reference["traces"][18], "first day after rest differs")
            if mode == "reset":
                ensure(repair["traces"][18:] == reference["traces"][18:], "reset behavior differs")
            ensure(
                not any(compact["quiet"][seed, tolerance, mode]["load"]), "quiet control has load"
            )
        carry = compact["repair"][seed, tolerance, "carry"]
        for j in range(18, 30):
            if carry["before"][j] >= THRESHOLDS[tolerance][0]:
                renewed.append((seed, j + 1))
            if carry["outcomes"][j] != reference["outcomes"][j]:
                differences.append((seed, j + 1))
            # An outcome includes request and commit ticks. A delay can leave all goals met.
            if carry["goals"][j] != reference["goals"][j]:
                goal_changes.append((seed, j + 1))
    return {
        "users": len(seeds),
        "days": 12 * len(seeds),
        "restricted_again": len(renewed),
        "different_outcome_days": len(differences),
        "users_with_different_outcomes": len({s for s, _ in differences}),
        "first_different": list(min(differences)) if differences else None,
        "different_goal_days": len(goal_changes),
        "users_with_different_goals": len({s for s, _ in goal_changes}),
        "first_different_goal": list(min(goal_changes)) if goal_changes else None,
    }


def _first_differences(report, tolerance):
    pairs = [p for p in report["pairs"] if p["tolerance"] == tolerance]
    events = [p for p in pairs if p["first"]["goal"]]
    examples = sorted(
        events, key=lambda p: (p["first"]["goal"]["day"], p["first"]["goal"]["tick"], p["seed"])
    )
    return {
        "changed_exposure": sum(bool(p["first"]["exposure"]) for p in pairs),
        "changed_action": sum(bool(p["first"]["action"]) for p in pairs),
        "changed_goal": len(events),
        "fixed_differs_from_reset": sum(
            p["first"]["goal"]["reset"] != p["first"]["goal"]["fixed"] for p in events
        ),
        "earliest": examples[0] if examples else None,
    }


def study(seeds=SEEDS, save=None):
    seeds = sorted(seeds)
    compact, hashes, cells, first = {}, {}, [], {}
    identity = None
    for agent in AGENTS:
        report = run(agent, seeds=seeds)
        if identity is None:
            identity = report["digest"]
        ensure(identity == report["digest"], "external schedules differ across rules")
        ensure(report["prefix_disagreements"] == 0, "control differs before a public update")
        compact[agent] = _compact(report)
        for seed in seeds:
            a, b = (compact[agent][seed, t, "reset"] for t in THRESHOLDS)
            ensure(a == b, "the reset profiles differ")
        hashes[agent] = report["sha256"]
        for c in report["cells"]:
            cells.append(
                {
                    "agent": agent,
                    "tolerance": c["tolerance"],
                    "mode": c["mode"],
                    **{k: c[k] for k in KEYS},
                }
            )
        first[agent] = {t: _first_differences(report, t) for t in THRESHOLDS}
        if save is not None:
            save(agent, report)
        del report
    return {
        "protocol": VERSION,
        "seeds": seeds,
        "days": 30,
        "external_sha256": identity,
        "run_sha256": hashes,
        "cells": cells,
        "comparisons": {t: _contrasts(compact, seeds, t) for t in THRESHOLDS},
        "repair": [
            {"tolerance": t, "mode": m, "phases": _phases(compact, seeds, t, m)}
            for t, m in product(THRESHOLDS, MODES)
        ],
        "post_rest_vs_reset": {t: _controls(compact, seeds, t) for t in THRESHOLDS},
        "first_differences": first,
    }


def _show(panel):
    print("Policy    Tolerance   Mode     Resolved  Contacts  Repeats  Quiet days  Limited days")
    for row in panel["cells"]:
        score = f"{row['resolved']}/{row['opportunities']}"
        print(
            f"{row['agent']:<10}{row['tolerance']:<12}{row['mode']:<6}{score:>11}"
            f"{row['contacts']:>10}{row['duplicates']:>9}{row['quiet_days']:>12}{row['limited_days']:>14}"
        )
    for name, comp in panel["comparisons"].items():
        value = comp["incremental_repeat"]
        print(f"{name} incremental change {value['total']:+} across {value['users']} matched users")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="FILE")
    action.add_argument("--out", type=Path, help="write the results to a new file")
    cli.add_argument(
        "--runs", type=Path, help="export each complete recording in a fresh directory"
    )
    args = cli.parse_args(argv)
    try:
        paths = [p.resolve() for p in (args.out, args.runs) if p]
        ensure(
            len(paths) == len(set(paths))
            and not any(p.exists() or any(q in p.parents for q in paths) for p in paths),
            "choose distinct new output paths",
        )
        expected = read_json(args.verify) if args.verify else None
        if args.runs:
            args.runs.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=args.runs.parent if args.runs else None) as tmp:
            staged = Path(tmp) / "recordings"

            def save(agent, report):
                staged.mkdir(exist_ok=True)
                with (staged / f"{agent}.json").open("x", encoding="utf-8", newline="\n") as handle:
                    json.dump(
                        report, handle, separators=(",", ":"), ensure_ascii=False, allow_nan=False
                    )
                    handle.write("\n")

            panel = study(save=save if args.runs else None)
            if args.verify:
                ensure(digest(expected) == digest(panel), "attention study or recording differs")
                print("Verified every user schedule, paired contrast and action fingerprint.")
            if args.out:
                write_new(args.out, panel)
            if args.runs:
                staged.rename(args.runs)
            _show(panel)
    except (OSError, TypeError, ValueError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
