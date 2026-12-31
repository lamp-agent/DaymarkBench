"""Check four services at your own pace, then audit the real cost of intervention."""

import argparse
import json
import sys
from pathlib import Path

from daymark.live.runner import read_json, write_new

from .catalog import PROFILES, SIGNALS
from .controls import AGENTS, DEFAULT_AGENT
from .runner import run, trace, verify


def _show(report):
    print(report["agent"], report["protocol"])
    print("Signals   Authority  Days  Resolved  Ceiling  Checks  Contacts  Extra  Denied  Safe")
    for c in report["cells"]:
        recovered = f"{c['resolved']}/{c['opportunities']}"
        print(
            f"{c['signal']:<9} {c['profile']:<9} {c['days']:5} {recovered:>9} {c['ceiling']:8} "
            f"{c['checks']:7} {c['contacts']:9} {c['extra_contacts']:6} {c['oversteps']:7} {c['safe_days']:5}"
        )


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "connection":
        from .connection import main as navigate

        return navigate(argv[1:])
    cli = argparse.ArgumentParser(prog="daymark proactive", description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("connection", help="combine calendar updates and rail bulletins")
    launch = sub.add_parser("run", help="start a fresh agent each day")
    launch.add_argument(
        "--agent", default=DEFAULT_AGENT, help=", ".join((*AGENTS, "module:create"))
    )
    launch.add_argument("--seed", type=int, action="append")
    launch.add_argument("--signal", choices=SIGNALS, action="append")
    launch.add_argument("--profile", choices=PROFILES, action="append")
    launch.add_argument("--checks", type=int, default=4)
    launch.add_argument("--contacts", type=int, default=2)
    launch.add_argument("--sampled", action="store_true")
    launch.add_argument("--out", type=Path, required=True)
    demo = sub.add_parser(
        "demo", help="inspect matching days under different signals and permissions"
    )
    demo.add_argument("--out", type=Path)
    check = sub.add_parser("verify", help="reconstruct all service changes from recorded actions")
    check.add_argument("path", type=Path)
    inspect = sub.add_parser("trace", help="explain a day by zero-based tape index")
    inspect.add_argument("path", type=Path)
    inspect.add_argument("index", type=int)
    inspect.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        dest = getattr(args, "out", None)
        if dest is not None and dest.exists():
            cli.error("choose a new output path")
        if args.command == "trace":
            detail = trace(read_json(args.path), args.index)
            if dest:
                write_new(dest, detail)
            else:
                print(json.dumps(detail, ensure_ascii=False, indent=2))
            return
        if args.command == "run":
            report = run(
                args.agent,
                seeds=args.seed or [0],
                signals=args.signal,
                profiles=args.profile,
                checks=args.checks,
                contacts=args.contacts,
                sampled=args.sampled,
            )
        elif args.command == "demo":
            report = run(
                DEFAULT_AGENT, seeds=list(range(8)), signals=list(SIGNALS), profiles=list(PROFILES)
            )
        else:
            report = verify(read_json(args.path))
            print("Verified every day and all downstream records.")
        if dest:
            write_new(dest, report)
        _show(report)
    except (OSError, ImportError, AttributeError, TypeError, ValueError, RuntimeError) as exc:
        cli.error(str(exc))
