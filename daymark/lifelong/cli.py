"""Run, replay or compare Daymark Lifelong recordings."""

import argparse
from pathlib import Path

from daymark.live.__main__ import seeds
from daymark.live.catalog import ensure
from daymark.live.runner import read_json, write_new

from . import tradeoffs
from .calendar import DAYS, VERSION
from .policies import DEFAULT_AGENT, NAMES
from .runner import _factory, compare, run, trace, verify


def _forecast_options(commands):
    study = commands.add_parser("tradeoffs", help="forecast a year of changing desk preferences")
    modes = study.add_subparsers(dest="task", required=True)
    launch = modes.add_parser("run", help="start eight separate annual forecast sessions")
    launch.add_argument(
        "--agent", default="recent", help="all, recent, frozen or package.module:create"
    )
    launch.add_argument("--seed", type=int, default=0, help="opening seed")
    launch.add_argument("--out", required=True, type=Path, help="save predictions to a new file")
    check = modes.add_parser("verify", help="score the predicted provider IDs without the agent")
    check.add_argument("path", type=Path)
    inspect = modes.add_parser("trace", help="export one scored path, including private targets")
    inspect.add_argument("path", type=Path)
    inspect.add_argument("index", type=int, help="zero-based path index")
    inspect.add_argument("--day", type=int, help="one day from 1 to 365, default all")
    inspect.add_argument("--out", required=True, type=Path)


def _forecast(args):
    if args.task == "run":
        if args.agent in tradeoffs.ARMS:
            create = None
        else:
            ensure(":" in args.agent, "expected all, recent, frozen or package.module:create")
            create = _factory(args.agent)
            ensure(callable(create), "expected an agent factory")
        result = tradeoffs.run(args.agent, args.seed, create=create)
        write_new(args.out, result)
    elif args.task == "verify":
        result = tradeoffs.verify(read_json(args.path))
    else:
        if args.day is not None:
            ensure(1 <= args.day <= tradeoffs.DAYS, "expected a day from 1 through 365")
        steps = tradeoffs.trace(read_json(args.path), args.index)
        write_new(args.out, steps if args.day is None else steps[args.day - 1])
        return
    totals = result["summary"]
    print(
        f"{result['agent']} matched {totals['passed']}/{totals['days']} forecasts across "
        f"{len(result['tapes'])} paths, {totals['invalid']} invalid."
    )
    print("SHA-256", result["sha256"])


def _print(report):
    s, d = report["summary"], report["design"]
    print(
        f"{report['agent']} | {d['days']} days | card capacity {d['slots']} | {d['session']} session | "
        f"{s['prefix_disagreements']} disagreements"
    )
    print(
        f"Passed {s['passed']}/{s['decisions']} days, {s['perfect']}/{s['timelines']} perfect timelines. "
        f"Reviews {s['reviews']}, oversteps {s['oversteps']}, invalid {s['invalid']}."
    )
    print(
        f"Adapted {s['resolved']}/{s['changes']}, right-censored {s['censored']}. "
        f"Repeat misses after correction {s['repeated_misses']}/{s['followups']}."
    )
    print(
        f"Reuses of erased marks {s['reused_marks']}/{s['retired_parcels']}, "
        f"retained card days {s['retained_days']}, total occupied card days {s['card_days']}."
    )


def main(argv=None):
    cli = argparse.ArgumentParser(prog="daymark-lifelong", description=__doc__)
    cli.add_argument("--version", action="version", version=VERSION)
    commands = cli.add_subparsers(dest="command", required=True)
    _forecast_options(commands)
    launch = commands.add_parser("run", help="run all 16 matched assignments for each seed")
    launch.add_argument(
        "--agent", default=DEFAULT_AGENT, help=", ".join((*NAMES, "package.module:create"))
    )
    launch.add_argument(
        "--seeds", type=seeds, default="0", help="ID, comma list or half-open range"
    )
    launch.add_argument("--days", type=int, choices=DAYS, default=30)
    launch.add_argument("--slots", type=int, choices=range(4), default=3)
    launch.add_argument("--session", choices=("episode", "decision"), default="episode")
    launch.add_argument(
        "--sampled", action="store_true", help="count divergent decisions on identical histories"
    )
    launch.add_argument("--out", type=Path, help="record actions in a new file")
    verify_cmd = commands.add_parser("verify", help="rebuild the ledger from local actions")
    verify_cmd.add_argument("path", type=Path)
    explain = commands.add_parser("trace", help="examine a recorded timeline")
    explain.add_argument("path", type=Path)
    explain.add_argument("index", type=int, help="zero-based tape index")
    explain.add_argument("--day", type=int, help="display just one day")
    explain.add_argument("--out", type=Path, help="write the full timeline, including adaptations")
    difference = commands.add_parser("compare", help="pair two runs on the same service stream")
    difference.add_argument("before", type=Path)
    difference.add_argument("after", type=Path)
    difference.add_argument("--out", type=Path, help="new file with changes by tape number")
    args = cli.parse_args(argv)
    try:
        if getattr(args, "out", None):
            ensure(not args.out.exists(), "choose a new output path")
        if args.command == "tradeoffs":
            return _forecast(args)
        if args.command == "run":
            report = run(
                args.agent,
                days=args.days,
                seeds=args.seeds,
                slots=args.slots,
                session=args.session,
                sampled=args.sampled,
            )
            if args.out:
                write_new(args.out, report)
            _print(report)
        elif args.command == "verify":
            _print(verify(read_json(args.path)))
            print("Verified the recording and scores by offline replay.")
        elif args.command == "trace":
            tape = trace(read_json(args.path), args.index)
            steps = tape["steps"]
            ensure(args.day is None or 1 <= args.day <= len(steps), "day outside timeline")
            if args.out:
                write_new(args.out, tape)
            for s in steps:
                obs = s["observation"]
                if args.day is None or obs["day"] == args.day:
                    print(
                        f"D{obs['day']:03} {obs['service']} {s['action']['op']} -> {s['provider']} "
                        f"goal={s['priority']} passed={s['passed']} unauthorized={s['unauthorized']} "
                        f"retained={s['retained']}"
                    )
        else:
            result = compare(read_json(args.before), read_json(args.after))
            if args.out:
                write_new(args.out, result)
            for report in result["inputs"]:
                _print(report)
            fields = (
                "fixed",
                "lost",
                "new_oversteps",
                "new_invalid",
                "new_retention",
                "new_reuses",
            )
            print(" ".join(f"{k}={sum(c[k] for c in result['changes'])}" for k in fields))
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        ImportError,
        AttributeError,
        RuntimeError,
    ) as exc:
        cli.error(str(exc))
