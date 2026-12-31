"""Fit from earlier calendars, forecast on a new one and replay the results."""

import argparse
from importlib import import_module
from pathlib import Path

from daymark.live.__main__ import seeds
from daymark.live.catalog import ensure
from daymark.live.runner import read_json, write_new

from . import signals


def _load(name):
    module, sep, attribute = name.partition(":")
    ensure(
        sep and all(k.isidentifier() for k in module.split(".")) and attribute.isidentifier(),
        "use a trusted package.module:factory",
    )
    create = getattr(import_module(module), attribute, None)
    ensure(callable(create), "missing forecaster factory")
    return create


def main(argv=None):
    cli = argparse.ArgumentParser(prog="daymark journey signals", description=__doc__)
    commands = cli.add_subparsers(dest="task", required=True)
    learn = commands.add_parser("fit", help="estimate purchase rates from calibration months")
    learn.add_argument("--seeds", type=seeds, required=True, help="distinct IDs, e.g. 0:2")
    learn.add_argument("--out", type=Path, required=True)
    check = commands.add_parser("verify-fit", help="regenerate calibration months and rates")
    check.add_argument("path", type=Path)
    launch = commands.add_parser("run", help="forecast eight quotes on four dates")
    train = launch.add_mutually_exclusive_group(required=True)
    train.add_argument("--fit", type=Path)
    train.add_argument("--agent", help="trusted Python forecaster, package.module:factory")
    launch.add_argument("--seed", type=int, required=True)
    launch.add_argument("--view", choices=signals.VIEWS, default="initial")
    launch.add_argument("--out", type=Path, required=True)
    verify = commands.add_parser("verify", help="replay recorded predictions without the agent")
    verify.add_argument("path", type=Path)
    verify.add_argument("--fit", type=Path, help="also compare predictions with this fit")
    show = commands.add_parser("trace", help="inspect one month after replay")
    show.add_argument("path", type=Path)
    show.add_argument("index", type=int, help="zero-based branch number")
    show.add_argument("--day", type=int, choices=signals.ORDERS)
    show.add_argument("--out", type=Path, required=True)

    args = cli.parse_args(argv)
    try:
        if hasattr(args, "out"):
            ensure(not args.out.exists(), "choose a fresh output path")
        if args.task == "fit":
            data = signals.fit(sorted(args.seeds))
        elif args.task == "verify-fit":
            data = signals.check_fit(read_json(args.path), rebuild=True)
        elif args.task == "run":
            data = signals.run(
                args.seed,
                args.view,
                model=read_json(args.fit) if args.fit else None,
                create=_load(args.agent) if args.agent else None,
            )
        elif args.task == "verify":
            data = signals.verify(
                read_json(args.path), model=read_json(args.fit) if args.fit else None
            )
        else:
            data = signals.trace(read_json(args.path), args.index, args.day)
        if hasattr(args, "out"):
            write_new(args.out, data)
    except (ValueError, OSError, TypeError, IndexError, KeyError, ImportError, AttributeError) as e:
        cli.error(str(e))
    if data["kind"] == "predictions":
        n = sum(r["counts"]["correct"] for r in data["months"] if not r["withdraw"])
        print(f"{data['view']}: {n}/64 forecasts correct on the continuing-grant branches")
    print(data["kind"], data.get("sha256", data.get("source")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
