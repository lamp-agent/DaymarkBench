"""Paired preference, permission and irrelevant-history interventions."""

import argparse
import json
import sys
from pathlib import Path

from ..live.__main__ import seeds
from ..live.runner import read_json, write_new, write_text
from . import VERSION
from .catalog import VIEWS, WORLDS, prepare
from .runner import run, verify


def _summary(report):
    print(f"Daymark Forks {VERSION} / {report['agent']} / {report['view']}")
    print("Dataset SHA-256", report["digest"])
    for key, r in report["metrics"]["rates"].items():
        pct = "n/a" if r["rate"] is None else f"{r['rate']:.1%}"
        print(f"{key:28} {r['count']:5}/{r['total']:<5} {pct:>7}")
    if report["usage"]:
        print("Usage", json.dumps(report["usage"], sort_keys=True))


def _progress(world, seed, i, n):
    print(f"{world} seed={seed}  {i}/{n}", file=sys.stderr, flush=True)


def parser():
    cli = argparse.ArgumentParser(prog="daymark-forks", description=__doc__)
    cli.add_argument("--version", action="version", version=VERSION)
    commands = cli.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="check the factorial design")
    trial = commands.add_parser("run", help="evaluate a policy on isolated histories")
    for sub, default in ((validate, "0:10"), (trial, "0")):
        sub.add_argument(
            "--world",
            choices=WORLDS,
            action="append",
            help="one or more worlds (repeat flag), default all",
        )
        sub.add_argument(
            "--seeds",
            type=seeds,
            default=default,
            help=f"nonnegative integer, comma list, start:stop (default {default})",
        )
    trial.add_argument(
        "--agent",
        default="first",
        help="first, options-only, learned, model or a trusted package.module:create",
    )
    trial.add_argument("--view", choices=VIEWS, default="full")
    trial.add_argument("--out", type=Path, required=True)
    trial.add_argument("--cache", type=Path, help="cache each isolated decision")
    trial.add_argument("--progress", action="store_true")
    check = commands.add_parser("verify", help="offline regrade from answers")
    check.add_argument("trace", type=Path)
    html = commands.add_parser("report", help="build an offline paired comparison explorer")
    html.add_argument("trace", type=Path)
    html.add_argument("--out", type=Path, required=True)
    compare = commands.add_parser("compare", help="policy or view comparison B minus A")
    compare.add_argument("a", type=Path)
    compare.add_argument("b", type=Path)
    compare.add_argument("--out", type=Path)
    return cli


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    try:
        if getattr(args, "out", None) and args.out.exists():
            raise FileExistsError(f"choose a new output path, already exists: {args.out}")
        if args.command == "validate":
            worlds = args.world or list(WORLDS)
            rows, sha = prepare(worlds, args.seeds, "full")
            print(
                json.dumps(
                    {
                        "version": VERSION,
                        "digest": sha,
                        "worlds": worlds,
                        "seeds": args.seeds,
                        "panels": len(rows) // 8,
                        "decisions": len(rows),
                        "edges_per_factor": len(rows) // 2,
                    },
                    indent=2,
                )
            )
        elif args.command == "run":
            report = run(
                args.world or list(WORLDS),
                args.seeds,
                args.agent,
                args.view,
                cache=args.cache,
                progress=_progress if args.progress else None,
            )
            write_new(args.out, verify(report))
            _summary(report)
        elif args.command == "verify":
            _summary(verify(read_json(args.trace)))
            print("Verified all Forks decisions and scores.")
        elif args.command == "compare":
            from .inference import compare

            result = compare(verify(read_json(args.a)), verify(read_json(args.b)))
            if args.out:
                write_new(args.out, result)
            print(json.dumps(result, indent=2))
        else:
            from .viewer import render

            write_text(args.out, render(verify(read_json(args.trace))))
            print(f"Saved {args.out}")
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
