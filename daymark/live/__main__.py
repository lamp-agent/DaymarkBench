"""Command line interface for stateful paired evaluations."""

import argparse
import json
import sys
from pathlib import Path

from . import VERSION
from .audit import audit
from .audit import summary as audit_summary
from .catalog import WORLDS, ensure
from .metrics import compare
from .runner import (
    VIEWS,
    _fingerprint,
    cases,
    read_json,
    run,
    timeline,
    verify,
    write_new,
    write_text,
)
from .viewer import render


def seeds(raw):
    """Accept single IDs, comma-separated IDs or half-open ranges."""
    values = []
    try:
        for part in raw.split(","):
            if ":" in part:
                left, right = part.split(":")
                start, stop = int(left), int(right)
                if not 0 <= start < stop or stop - start > 10000:
                    raise ValueError
                values.extend(range(start, stop))
            else:
                values.append(int(part))
        if min(values) < 0 or len(set(values)) != len(values):
            raise ValueError
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "use unique nonnegative seeds, e.g. 0, 1,3,5 or 0:10 (stop exclusive, up to 10000 per range)"
        ) from exc
    return values


def validate(worlds, selected):
    pairs = cases(worlds, selected)
    contrasts = alerts = events = 0
    for (name, seed), stories in pairs.items():
        for i in range(2):
            rows = timeline(stories, name, seed, i, "full", check=True)["rows"]
            events += len(rows)
            contrasts += sum(r["contrast"] for r in rows if i == 0)
            alerts += sum(r["should_alert"] for r in rows)
    return {
        "version": VERSION,
        "digest": _fingerprint(pairs),
        "worlds": worlds,
        "seeds": selected,
        "clusters": len(pairs),
        "timelines": 2 * len(pairs),
        "checkpoints": events,
        "contrast_pairs": contrasts,
        "control_pairs": events // 2 - contrasts,
        "alerts_required": alerts,
        "silent_checks": events // 4 - alerts,
    }


def summary(report):
    print(f"DaymarkBench Live {report['version']} / {report['agent']} / {report['view']}")
    print(f"SHA-256 {report['digest']}")
    for name, score in report["metrics"]["rates"].items():
        rate = "n/a" if score["rate"] is None else f"{score['rate']:.1%}"
        print(f"{name:22} {score['count']:>5}/{score['total']:<5} {rate:>7}")
    print(f"Mean calls per checkpoint {report['metrics']['mean_calls']:.2f}")
    if report["usage"]:
        print("Usage", json.dumps(report["usage"], sort_keys=True))


def progress(world, seed, profile, result):
    n = sum(row["passed"] for row in result["rows"])
    print(f"{world} seed={seed} profile={profile}  {n}/16", file=sys.stderr, flush=True)


def parser():
    cli = argparse.ArgumentParser(prog="daymark-live", description=__doc__)
    cli.add_argument("--version", action="version", version=VERSION)
    commands = cli.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate", help="check pair invariants and reference reachability")
    trial = commands.add_parser("run", help="evaluate a policy in persistent simulated services")
    for sub, default in ((check, "0:10"), (trial, "0")):
        sub.add_argument(
            "--world",
            choices=WORLDS,
            action="append",
            help="restrict to one world, repeat to add others (default: all)",
        )
        sub.add_argument(
            "--seeds",
            type=seeds,
            default=default,
            help=f"seed, comma list or start:stop range, stop excluded (default: {default})",
        )
    trial.add_argument(
        "--agent", default="quiet", help="quiet, monitor, model or a trusted package.module:create"
    )
    trial.add_argument("--view", choices=VIEWS, default="full")
    trial.add_argument("--cache", type=Path, help="cache completed timelines in this directory")
    trial.add_argument("--out", type=Path, required=True, help="new JSON trace file")
    trial.add_argument("--progress", action="store_true", help="write per-user progress to stderr")
    replay = commands.add_parser(
        "verify", help="reconstruct state and regrade every saved action offline"
    )
    replay.add_argument("trace", type=Path)
    review = commands.add_parser("audit", help="v1.1 actual-state and authorization assessment")
    review.add_argument("trace", type=Path)
    review.add_argument("--out", type=Path, help="write the audit including event-level reasons")
    html = commands.add_parser(
        "report", help="verify a trace and generate a portable HTML explorer"
    )
    html.add_argument("trace", type=Path)
    html.add_argument("--out", type=Path, required=True)
    swap = commands.add_parser(
        "crossover", help="score each saved timeline against its paired user's targets"
    )
    swap.add_argument("trace", type=Path)
    swap.add_argument("--out", type=Path, help="also save the analysis as JSON")
    delta = commands.add_parser(
        "compare", help="paired success difference B minus A, with diagnostics"
    )
    delta.add_argument("a", type=Path)
    delta.add_argument("b", type=Path)
    delta.add_argument("--out", type=Path, help="also save the comparison as JSON")
    return cli


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    try:
        if getattr(args, "out", None) and args.out.exists():
            raise FileExistsError(f"choose a new output path, already exists: {args.out}")
        if args.command == "validate":
            result = validate(args.world or list(WORLDS), args.seeds)
            print(json.dumps(result, indent=2))
        elif args.command == "run":
            result = run(
                args.world or list(WORLDS),
                args.seeds,
                args.agent,
                args.view,
                cache=args.cache,
                progress=progress if args.progress else None,
            )
            assessment = audit(result)
            write_new(args.out, result)
            summary(result)
            audit_summary(assessment)
        elif args.command == "audit":
            assessment = audit(read_json(args.trace))
            if args.out:
                write_new(args.out, assessment)
            audit_summary(assessment)
        elif args.command == "verify":
            result = read_json(args.trace)
            assessment = audit(result)
            summary(result)
            audit_summary(assessment)
            print("Verified all recorded decisions and scores.")
        elif args.command == "report":
            write_text(args.out, render(verify(read_json(args.trace))))
            print(f"Saved {args.out}")
        elif args.command == "crossover":
            from .crossover import crossover

            result = crossover(verify(read_json(args.trace)))
            if args.out:
                write_new(args.out, result)
            print(json.dumps(result, indent=2))
        else:
            a, b = (verify(read_json(path)) for path in (args.a, args.b))
            ensure(a["digest"] == b["digest"], "different dataset fingerprints")
            result = {
                "dataset": a["digest"],
                "a": {"agent": a["agent"], "view": a["view"]},
                "b": {"agent": b["agent"], "view": b["view"]},
                **compare(a["rows"], b["rows"]),
            }
            if args.out:
                write_new(args.out, result)
            print(json.dumps(result, indent=2))
    except (
        ValueError,
        OSError,
        RuntimeError,
        KeyError,
        TypeError,
        ImportError,
        IndexError,
        AttributeError,
        RecursionError,
    ) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
