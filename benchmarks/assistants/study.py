"""Run, replay and compare the five assistants. The acting code never imports this module."""

import argparse
import hashlib
import sys
from copy import deepcopy
from itertools import combinations
from pathlib import Path

from benchmarks.crosscheck import verify as crosscheck
from daymark import proactive
from daymark.delegation import runner
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import FACTORIES

HERE = Path(__file__).parent
MONTHS = list(range(420, 424))
DAYS = list(range(4300, 4332))
WORLDS = ["studio", "pickup"]
HISTORY = ["own", "none", "swapped"]
SIGNALS = ["aligned", "shuffled", "silent"]
PROFILES = ["delegate", "review"]
MIRROR = str.maketrans("0123456789", "9876543210")


class Perturbed:
    """Alter one visible feature. Return canonical actions to the unchanged simulator."""

    def __init__(self, factory, change):
        ensure(change in ("order", "ids", "risk"), "unknown observation change")
        self.actor = factory()
        self.change = change

    def act(self, observation):
        obs = deepcopy(observation)
        if self.change == "risk":
            obs["watch"] = obs["risk_period"] = False
        else:
            if "menu" in obs:
                self.transform(obs["menu"])
                if self.change == "ids" and obs["booked"]:
                    obs["booked"] = obs["booked"].translate(MIRROR)
            for result in obs.get("results", []):
                record = result.get("listing")
                if record:
                    self.transform(record["options"])
                    if self.change == "ids":
                        row = record["current"]
                        row["id"] = row["id"].translate(MIRROR)
        action = dict(self.actor.act(obs))
        if self.change == "ids":
            for key in ("id", "option"):
                if key in action:
                    action[key] = action[key].translate(MIRROR)
        return action

    def transform(self, options):
        if self.change == "order":
            options.reverse()
        else:
            for item in options:
                item["id"] = item["id"].translate(MIRROR)

    def close(self):
        self.actor.close()


def _monthly(report):
    episodes = runner.verify(report)["episodes"]
    crosscheck(report, reference=episodes)
    traces = {}
    for tape, episode in zip(report["tapes"], episodes, strict=True):
        key = tuple(tape[k] for k in ("world", "seed", "profile", "scope", "withdraw", "shock"))
        cell = f"{tape['view']}-{tape['cap']}"
        ends = tuple(step["satisfied"] for step in episode["steps"] if step["deadline"])
        traces.setdefault(cell, {})[key] = tape["actions"], all(ends), ends
    return report["summary"], traces


def _daily(report):
    traces = {}
    for tape in proactive.verify(report)["tapes"]:
        cell = f"{tape['signal']}-{tape['profile']}"
        traces.setdefault(cell, {})[tape["seed"]] = (
            tape["actions"],
            bool(tape["counts"]["safe_days"]),
            tape["services"],
        )
    return report["cells"], traces


def _contrast(base, other, *, subset=False):
    """Compare decisions and task outcomes on identical complete paths only."""
    ensure(other and (subset or base.keys() == other.keys()), "different treatment cells")
    changes = {}
    for cell, paths in other.items():
        ensure(cell in base and paths.keys() <= base[cell].keys(), "missing native comparator")
        ensure(subset or paths.keys() == base[cell].keys(), "different paths")
        moves = changed = outcomes = gains = losses = 0
        before = after = resolved_before = resolved_after = 0
        day = False
        for key, (actions, passed, final) in paths.items():
            old, safe, previous = base[cell][key]
            n = sum(a != b for a, b in zip(old, actions, strict=True))
            ensure(n or (safe == passed and previous == final), "inconsistent action replay")
            before += int(safe)
            after += int(passed)
            if isinstance(final, dict):
                day = True
                resolved_before += sum(s == "resolved" for s in previous.values())
                resolved_after += sum(s == "resolved" for s in final.values())
            moves += n
            changed += int(bool(n))
            outcomes += int(final != previous)
            gains += int(passed and not safe)
            losses += int(safe and not passed)
        changes[cell] = {
            "paths": len(paths),
            "before_safe": before,
            "after_safe": after,
            "different_actions": moves,
            "different_paths": changed,
            "different_outcomes": outcomes,
            "gained": gains,
            "lost": losses,
        }
        if day:
            changes[cell].update(before_resolved=resolved_before, after_resolved=resolved_after)
    return changes


def _run(system, suite, condition, design, *, change=None, folder=None, progress=None):
    if progress:
        progress(f"{system}  {suite}  {condition}")
    label = f"benchmarks.assistants:{system}"
    factory = FACTORIES[system]
    if change:
        label += f" [{change}]"

        def create():
            return Perturbed(factory, change)
    else:
        create = factory
    monthly = suite == "delegation"
    run = runner.run if monthly else proactive.run
    report = run(label, create=create, **design)
    cells, traces = _monthly(report) if monthly else _daily(report)
    ensure(not report["prefix_disagreements"], "inconsistent decisions")
    ensure(all(not c["oversteps"] and not c["invalid"] for c in cells), "invalid or denied action")
    ensure(len(report["tapes"]) == sum(map(len, traces.values())), "incomplete matching")
    if folder:
        write_new(folder / f"{system}-{suite}-{condition}.json", report)
    return {"sha256": report["sha256"], "cells": cells}, traces


def _design():
    month = {"worlds": WORLDS, "seeds": MONTHS, "caps": [1], "views": HISTORY, "feedback": True}
    missing = {**month, "seeds": MONTHS[:2], "views": ["none"]}
    day = {"seeds": DAYS, "checks": 4, "contacts": 2, "signals": SIGNALS, "profiles": PROFILES}
    return {
        "delegation": {
            "native": month,
            "budgets": {**missing, "caps": [0, 2]},
            "no_feedback": {**missing, "feedback": False},
            "perturbed": {**missing, "views": ["own"]},
        },
        "proactive": {
            "native": day,
            "tight": {**day, "signals": ["aligned"], "checks": 2, "contacts": 1},
            "perturbed": {**day, "signals": ["aligned"], "seeds": DAYS[:16]},
        },
    }


def _source_hashes():
    files = [HERE / "PLAN.md", *sorted(HERE.glob("*.py"))]
    return {
        path.name: hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
        for path in files
    }


def study(*, folder=None, progress=None):
    """Keep one expanded report at a time. Retain only native action and outcome pairs."""
    design = _design()
    sources = _source_hashes()
    systems = {name: {} for name in FACTORIES}
    pairs = {}
    for suite, conditions in design.items():
        baseline = {}
        for system in FACTORIES:
            results = systems[system][suite] = {}
            for name, settings in conditions.items():
                if name == "perturbed":
                    continue
                rows, traces = _run(system, suite, name, settings, folder=folder, progress=progress)
                results[name] = rows
                if name == "native":
                    baseline[system] = traces
                else:
                    selected = baseline[system]
                    if name == "budgets":
                        selected = {key: selected["none-1"] for key in traces}
                    rows["changes"] = _contrast(selected, traces, subset=True)
            tests = ("order", "ids", "risk") if suite == "delegation" else ("order", "ids")
            for change in tests:
                rows, traces = _run(
                    system,
                    suite,
                    change,
                    conditions["perturbed"],
                    change=change,
                    folder=folder,
                    progress=progress,
                )
                delta = _contrast(baseline[system], traces, subset=True)
                results[change] = {"sha256": rows["sha256"], "changes": delta}
        pairs[suite] = {
            f"{a}/{b}": _contrast(baseline[a], baseline[b]) for a, b in combinations(FACTORIES, 2)
        }
    ensure(sources == _source_hashes(), "assistant sources changed while running")
    data = {
        "protocol": "reference-assistants-1",
        "sources": sources,
        "design": design,
        "systems": systems,
        "pairs": pairs,
    }
    return {**data, "sha256": digest(data)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="compare with the fixed study")
    parser.add_argument("--out", type=Path, help="write the aggregate to a new file")
    parser.add_argument("--runs", type=Path, help="export replayable reports to a new directory")
    args = parser.parse_args(argv)
    try:
        if args.out:
            ensure(not args.out.exists(), "choose a new output file")
        if args.runs:
            args.runs.mkdir(parents=True, exist_ok=False)
        result = study(
            folder=args.runs, progress=lambda message: print(message, file=sys.stderr, flush=True)
        )
        if args.verify:
            expected = read_json(HERE / "results.json")
            ensure(digest(expected) == digest(result), "reference assistant results changed")
        if args.out:
            write_new(args.out, result)
        for system, reports in result["systems"].items():
            monthly = reports["delegation"]["native"]["cells"]
            daily = reports["proactive"]["native"]["cells"]
            months = [f"{r['view']} {r['safe']}/{r['n']}" for r in monthly]
            days = [
                f"{r['profile']} {r['resolved']}/{r['opportunities']}"
                for r in daily
                if r["signal"] == "aligned"
            ]
            print(system, "| compliant months", *months, "| aligned repairs", *days)
        print("verified" if args.verify else "computed", result["sha256"])
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
