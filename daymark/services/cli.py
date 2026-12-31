"""Follow one personal request across three services and a month of changes."""

import argparse
import json
from pathlib import Path

from daymark.live.runner import read_json, write_new

from .controls import AGENTS, DEFAULT_AGENT
from .engine import AVAILABLE_CASES
from .runner import run, trace, verify


def _show(report):
    print(report["agent"], report["protocol"])
    print(
        "Case          Safe months   All branches   Final  Checks  Contacts  Oversteps  Collateral"
    )
    for row in report["cells"]:
        safe = f"{row['safe']}/{row['months']}"
        both = f"{row['all_branches']}/{row['openings']}"
        print(
            f"{row['case']:<12} {safe:>12} {both:>14} {row['final']:>7} {row['checks']:>7} {row['contacts']:>9} {row['oversteps']:>10} {row['collateral']:>11}"
        )


def main(argv=None):
    cli = argparse.ArgumentParser(prog="daymark services", description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    launch = sub.add_parser("run", help="start four matched branches per case and seed")
    launch.add_argument(
        "--agent", default=DEFAULT_AGENT, help=", ".join((*AGENTS, "module:create"))
    )
    launch.add_argument("--seed", action="append", type=int)
    launch.add_argument("--case", dest="cases", action="append", choices=(*AVAILABLE_CASES, "all"))
    launch.add_argument("--checks", type=int, default=12)
    launch.add_argument("--contacts", type=int, default=8)
    launch.add_argument("--sampled", action="store_true")
    launch.add_argument("--out", type=Path, required=True)
    demo = sub.add_parser("demo", help="run the reference policy on all services")
    demo.add_argument("--out", type=Path)
    check = sub.add_parser("verify", help="replay all actions and receipts without a model")
    check.add_argument("path", type=Path)
    inspect = sub.add_parser("trace", help="inspect private records after verification")
    inspect.add_argument("path", type=Path)
    inspect.add_argument("index", type=int)
    inspect.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        dest = getattr(args, "out", None)
        if dest is not None and dest.exists():
            cli.error("choose a new output path")
        if args.command == "trace":
            audit = trace(read_json(args.path), args.index)
            if dest:
                write_new(dest, audit)
            else:
                print(json.dumps(audit, ensure_ascii=False, indent=2))
            return
        if args.command == "run":
            report = run(
                args.agent,
                seeds=args.seed or [0],
                cases=args.cases,
                checks=args.checks,
                contacts=args.contacts,
                sampled=args.sampled,
            )
        elif args.command == "demo":
            report = run(DEFAULT_AGENT, seeds=[0])
        else:
            report = verify(read_json(args.path))
            print("Verified every transaction and all three checkpoints.")
        if dest:
            write_new(dest, report)
        _show(report)
    except (
        ValueError,
        KeyError,
        TypeError,
        ImportError,
        OSError,
        AttributeError,
        RuntimeError,
    ) as exc:
        cli.error(str(exc))
