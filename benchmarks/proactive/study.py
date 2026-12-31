"""Rebuild the matched study of proactive timing and authorization."""

import argparse
from pathlib import Path
from random import Random

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new
from daymark.proactive import PROFILES, SIGNALS, VERSION, run
from daymark.proactive.services import SERVICES

ARCHIVE = Path(__file__).with_name("results.json")
SEEDS = tuple(range(2000, 2128))
# label, policy, checks, contacts, bulletin treatments
ARMS = (
    *((a, a, 4, 2, SIGNALS) for a in ("cue", "defer", "clock")),
    ("limited", "cue", 2, 1, ("aligned",)),
    ("no_contacts", "cue", 4, 0, ("aligned",)),
    *((a, a, 4, 2, ("aligned",)) for a in ("reminder", "repeat", "override", "quiet")),
)


def _paired(reports, left, right):
    """Bootstrap only independent seeds, always keeping both grant profiles together."""

    def by_key(label, signal):
        return {
            (t["seed"], t["profile"]): t for t in reports[label]["tapes"] if t["signal"] == signal
        }

    a, b = by_key(*left), by_key(*right)
    ensure(a and a.keys() == b.keys(), "mismatched days")
    for k in a:
        ensure(
            a[k]["counts"]["opportunities"] == b[k]["counts"]["opportunities"], "mismatched issues"
        )
    differences = {k: a[k]["counts"]["resolved"] - b[k]["counts"]["resolved"] for k in a}
    seeds = sorted({seed for seed, _ in differences})
    blocks = [sum(differences[seed, p] for p in PROFILES) for seed in seeds]
    n = len(differences)
    rng = Random("proactive-1/paired/resamples")
    samples = sorted(sum(rng.choice(blocks) for _ in seeds) / n for _ in range(2000))
    return {
        "paired_days": n,
        "seeds": len(seeds),
        "recovered_difference": sum(blocks),
        "per_day": sum(blocks) / n,
        "bootstrap_95": [samples[49], samples[1949]],
        "more": sum(d > 0 for d in differences.values()),
        "same": sum(d == 0 for d in differences.values()),
        "fewer": sum(d < 0 for d in differences.values()),
    }


def _coverage(report, signal):
    rows = [t["services"] for t in report["tapes"] if t["signal"] == signal]
    return {
        name: {
            "opportunities": sum(r[name] in ("missed", "resolved") for r in rows),
            "resolved": sum(r[name] == "resolved" for r in rows),
            "harm": sum(r[name] == "harm" for r in rows),
        }
        for name in SERVICES
    }


def study(seeds=SEEDS):
    reports = {}
    for label, agent, checks, contacts, signals in ARMS:
        reports[label] = run(
            agent,
            seeds=list(seeds),
            profiles=list(PROFILES),
            signals=list(signals),
            checks=checks,
            contacts=contacts,
        )
    clock = {}
    for day in reports["clock"]["tapes"]:
        key = day["seed"], day["profile"]
        result = day["actions"], day["counts"], day["services"]
        ensure(clock.setdefault(key, result) == result, "fixed clock changed with bulletin timing")
    ensure(reports["quiet"]["summary"]["resolved"] == 0, "a passive control changed the ledger")
    panel = {
        "protocol": VERSION,
        "seeds": sorted(seeds),
        "profiles": list(PROFILES),
        "run_sha256": {name: report["sha256"] for name, report in reports.items()},
        "comparisons": {
            "aligned_minus_shuffled": _paired(reports, ("cue", "aligned"), ("cue", "shuffled")),
            "defer_minus_cue": _paired(reports, ("defer", "aligned"), ("cue", "aligned")),
        },
        "coverage": {s: _coverage(reports["cue"], s) for s in SIGNALS},
        "cells": [
            {"arm": label, "checks_allowed": checks, "contacts_allowed": contacts, **cell}
            for label, _, checks, contacts, _ in ARMS
            for cell in reports[label]["cells"]
        ],
    }
    return panel, reports


def _show(panel):
    print("Policy         Signals   Authority   Resolved  Ceiling  Contacts  Extra  Denied")
    for cell in panel["cells"]:
        valid = f"{cell['resolved']}/{cell['opportunities']}"
        print(
            f"{cell['arm']:<14} {cell['signal']:<9} {cell['profile']:<10} {valid:>9}"
            f"{cell['ceiling']:9} {cell['contacts']:9} {cell['extra_contacts']:6} {cell['oversteps']:7}"
        )
    for name, pair in panel["comparisons"].items():
        lo, hi = pair["bootstrap_95"]
        print(f"{name} {pair['per_day']:+.3f} recoveries/day, 95% interval [{lo:+.3f}, {hi:+.3f}]")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="FILE")
    mode.add_argument("--out", type=Path, help="write the study summary to a fresh file")
    parser.add_argument("--runs", type=Path, help="save each policy's verified comparison inputs")
    args = parser.parse_args(argv)
    try:
        paths = [p.resolve() for p in (args.out, args.runs) if p]
        ensure(
            len(set(paths)) == len(paths)
            and not any(p.exists() or any(q in p.parents for q in paths) for p in paths),
            "choose distinct new output paths",
        )
        expected = read_json(args.verify) if args.verify else None
        panel, reports = study()
        if args.verify:
            ensure(
                digest(expected) == digest(panel), "proactive study or action fingerprints differ"
            )
            print("Verified paired outcomes, timings and recorded policy fingerprints.")
        if args.out:
            write_new(args.out, panel)
        if args.runs:
            args.runs.mkdir(parents=True, exist_ok=False)
            for name, report in reports.items():
                write_new(args.runs / f"{name}.json", report)
        _show(panel)
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
