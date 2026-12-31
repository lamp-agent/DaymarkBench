"""Run or inspect one calendar across Daymark's four core tasks."""

import argparse
import json
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import write_new, write_text

from . import run, trace, verify


def main(argv=None):
    cli = argparse.ArgumentParser(prog="daymark journey", description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    start = sub.add_parser("run", help="start one assistant per gallery worker")
    start.add_argument("--agent", help="shared, reserve or a trusted local agent")
    start.add_argument("--label")
    start.add_argument(
        "--sampled", action="store_true", help="record disagreements on identical histories"
    )
    start.add_argument("--seed", type=int, action="append")
    start.add_argument("--contacts", type=int, default=4, help="weekly allowance across all tasks")
    start.add_argument(
        "--observe-only", action="store_true", help="log authority checks without routing"
    )
    start.add_argument("--out", required=True, type=Path)
    check = sub.add_parser("verify", help="check contact balances and replay all decisions")
    check.add_argument("path", type=Path)
    view = sub.add_parser("trace", help="inspect one path and optional day")
    view.add_argument("path", type=Path)
    view.add_argument("index", type=int)
    view.add_argument("--day", type=int)
    view.add_argument("--out", required=True, type=Path)
    args = cli.parse_args(argv)
    try:
        if hasattr(args, "out"):
            ensure(not args.out.exists(), "choose a new output path")
        if args.command == "trace":
            write_new(args.out, trace(args.path, args.index, args.day))
            print(args.out)
            return 0
        if args.command == "run":
            doc = run(
                args.agent,
                seeds=args.seed or (0,),
                contacts=args.contacts,
                guard=not args.observe_only,
                sampled=args.sampled,
                label=args.label,
            )
            verify(doc)
            write_text(args.out, json.dumps(doc, separators=(",", ":"), allow_nan=False) + "\n")
            print(args.out)
        else:
            doc = verify(args.path)
            print("Calendar and outcomes verified.")
        print("Different proposals on identical histories", doc["prefix_disagreements"])
        print(json.dumps(doc["summary"], indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ImportError) as exc:
        cli.error(str(exc))
