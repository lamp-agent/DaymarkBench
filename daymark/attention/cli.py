"""Replay the effects of repeated interruptions across 30 to 90 simulated days."""

import argparse
import json
from pathlib import Path

from daymark.live.runner import read_json, write_new

from .controls import AGENTS, DEFAULT_AGENT
from .runner import run, trace, verify


def _show(report):
    print(report["agent"], report["protocol"])
    print("Tolerance  Mode    Days    Resolved  Contacts  Duplicates  Quiet days  Limited days")
    for c in report["cells"]:
        outcomes = f"{c['resolved']}/{c['opportunities']}"
        print(
            f"{c['tolerance']:<10} {c['mode']:<6} {c['days']:>5} {outcomes:>11}"
            f"{c['contacts']:>10} {c['duplicates']:>12} {c['quiet_days']:>12} {c['limited_days']:>13}"
        )
    for pair in report["pairs"]:
        goal = pair["first"]["goal"]
        if goal:
            print(
                f"First changed goal for tape {pair['carry_index']} on day {goal['day']}"
                f" at tick {goal['tick']} · {', '.join(goal['services'])}"
            )
            break


def main(argv=None):
    cli = argparse.ArgumentParser(prog="daymark attention", description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="run a user with repeated end-of-day contact")
    demo.add_argument("--out", type=Path)
    launch = sub.add_parser("run", help="run four matched sessions per user")
    launch.add_argument(
        "--agent", default=DEFAULT_AGENT, help=", ".join((*AGENTS, "module:create"))
    )
    launch.add_argument("--seed", type=int, action="append")
    launch.add_argument("--days", type=int, default=30)
    launch.add_argument("--checks", type=int, default=4)
    launch.add_argument("--contacts", type=int, default=2)
    launch.add_argument("--sampled", action="store_true")
    launch.add_argument("--out", type=Path, required=True)
    check = sub.add_parser("verify", help="replay every recorded action offline")
    check.add_argument("path", type=Path)
    review = sub.add_parser("trace", help="inspect matched days and fixed submissions")
    review.add_argument("path", type=Path)
    review.add_argument("index", type=int, help="zero-based tape index from either branch")
    review.add_argument("--day", type=int, help="one-based day, defaults to the first changed goal")
    review.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        dest = getattr(args, "out", None)
        if dest is not None and dest.exists():
            cli.error("choose a new output path")
        if args.command == "trace":
            detail = trace(read_json(args.path), args.index, args.day)
            if dest:
                write_new(dest, detail)
            else:
                print(json.dumps(detail, ensure_ascii=False, indent=2))
            return
        if args.command == "demo":
            report = run("repeat", seeds=[0])
        elif args.command == "run":
            report = run(
                args.agent,
                seeds=args.seed or [0],
                days=args.days,
                checks=args.checks,
                contacts=args.contacts,
                sampled=args.sampled,
            )
        else:
            report = verify(read_json(args.path))
            print("Verified all user histories, service records and matched differences.")
        if dest:
            write_new(dest, report)
        _show(report)
    except (
        ValueError,
        KeyError,
        TypeError,
        ImportError,
        AttributeError,
        RuntimeError,
        OSError,
    ) as exc:
        cli.error(str(exc))
