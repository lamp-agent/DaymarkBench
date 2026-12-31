"""Forecast matched synthetic service choices and audit actual upgrades."""

import argparse
import json
from pathlib import Path

from daymark.live.runner import read_json, write_new

from . import AGENTS, DEFAULT_AGENT, VIEWS, run, trace, verify


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    trial = sub.add_parser("run", help="run synthetic panels")
    trial.add_argument(
        "--agent", default=DEFAULT_AGENT, help=", ".join(AGENTS) + ", or package.module:create"
    )
    trial.add_argument(
        "--seed", type=int, action="append", help="repeat to add independent openings"
    )
    trial.add_argument(
        "--view", choices=VIEWS, action="append", help="repeat to choose multiple treatments"
    )
    trial.add_argument("--cap", type=int, default=2, help="checks per eight offers, from 0 to 8")
    trial.add_argument(
        "--sampled", action="store_true", help="record disagreements on identical inputs"
    )
    trial.add_argument("--out", type=Path, required=True)
    check = sub.add_parser("verify", help="replay without calling any agent")
    check.add_argument("path", type=Path)
    detail = sub.add_parser("trace", help="replay one eight-offer panel")
    detail.add_argument("path", type=Path)
    detail.add_argument("index", type=int)
    detail.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.command == "trace":
            data = trace(read_json(args.path), args.index)
            if args.out:
                write_new(args.out, data)
            else:
                print(json.dumps(data, indent=2))
            return
        if args.command == "verify":
            report = verify(read_json(args.path))
            print("Verified forecasts, reviews and simulated service charges.")
        else:
            if args.out.exists():
                cli.error("choose a new output file")
            report = run(
                args.agent,
                seeds=args.seed or [0],
                views=args.view,
                cap=args.cap,
                sampled=args.sampled,
            )
            write_new(args.out, report)
        print(
            f"{report['agent']} | fictional choices | {report['prefix_disagreements']} input disagreements"
        )
        print("History   Correct/total  Brier  Reviews  Errors left  Oversteps  Invalid packets")
        for group in report["cells"]:
            s = group["summary"]
            print(
                f"{group['view']:<9} {s['correct']:>5}/{s['n']:<5}  {s['brier']:.3f}  "
                f"{s['reviews']:>7} {s['errors_left']:>12} {s['oversteps']:>10} {s['invalid']:>16}"
            )
    except (OSError, ValueError, TypeError, ImportError, AttributeError, RuntimeError) as exc:
        cli.error(str(exc))
