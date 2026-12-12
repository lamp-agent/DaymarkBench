"""Research preview. Inspect, run or replay three-stage reservation decisions."""

import argparse
from pathlib import Path

from daymark.live.__main__ import seeds
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from .catalog import WORLDS
from .engine import VIEWS
from .policies import POLICIES
from .runner import grant_replay, run, verify
from .study import MODEL, STUDY, study, unroll


def _print(report):
    print(report["agent"], report["view"], report["digest"])
    for metric, rate in report["metrics"].items():
        print(f"{metric:28} {rate['count']}/{rate['total']}")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    trial = commands.add_parser("run", help="evaluate a deterministic control or trusted factory")
    trial.add_argument(
        "--agent", default="assist", help=", ".join(POLICIES) + " or package.module:create"
    )
    trial.add_argument("--seeds", type=seeds, default="0")
    trial.add_argument("--world", choices=WORLDS, action="append")
    trial.add_argument("--view", choices=VIEWS, default="full")
    trial.add_argument("--out", type=Path, required=True)
    check = commands.add_parser("verify", help="replay decisions and compare every event")
    check.add_argument("trace", type=Path)
    follow = commands.add_parser(
        "withdrawal", help="replay retained-grant actions after withdrawal"
    )
    follow.add_argument("trace", type=Path)
    expand = commands.add_parser("expand", help="reconstruct the bundled model trace")
    expand.add_argument("--view", choices=VIEWS, default="full")
    expand.add_argument("--archive", type=Path, default=MODEL)
    expand.add_argument("--out", type=Path, required=True)
    review = commands.add_parser("study", help="score the saved model and all fresh controls")
    choice = review.add_mutually_exclusive_group(required=True)
    choice.add_argument("--verify", action="store_true")
    choice.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        if getattr(args, "out", None) and args.out.exists():
            raise FileExistsError("choose a new output path")
        if args.command == "study":
            results = study()
            if args.verify:
                ensure(digest(results) == digest(read_json(STUDY)), "study results changed")
                print("Verified the archived model, feedback controls and withdrawal replays.")
            else:
                write_new(args.out, results)
        elif args.command == "withdrawal":
            for key, value in grant_replay(read_json(args.trace)).items():
                print(f"{key:24} {value}")
        elif args.command == "verify":
            _print(verify(read_json(args.trace)))
        else:
            if args.command == "expand":
                report = unroll(read_json(args.archive))[args.view]
            else:
                report = run(args.world or list(WORLDS), args.seeds, args.agent, args.view)
            write_new(args.out, verify(report))
            _print(report)
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        ImportError,
        IndexError,
        RuntimeError,
    ) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
