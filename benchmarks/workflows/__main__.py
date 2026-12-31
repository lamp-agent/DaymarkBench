"""Collect a local workflow or verify a portable record offline."""

import argparse
from pathlib import Path

from daymark.live.runner import read_json, write_new

from . import study


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python -m benchmarks.workflows", description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    collect = modes.add_parser("collect", help="run 16 isolated sessions with local Qwen")
    collect.add_argument("runtime", choices=study.RUNTIMES)
    collect.add_argument("directory", type=Path)
    collect.add_argument("--resume", action="store_true")
    verify = modes.add_parser("verify", help="replay an acquisition directory or record file")
    verify.add_argument("path", type=Path)
    verify.add_argument("--native", action="store_true", help="also rerun the pinned native tools")
    verify.add_argument("--out", type=Path, help="write a fresh Delegation report for tracing")
    args = cli.parse_args(argv)
    try:
        if args.mode == "collect":

            def progress(month, cached):
                status = "replay" if cached else "collect"
                print(f"{args.runtime} {month}/16 {status}", flush=True)

            result = study.collect(
                args.runtime, args.directory, resume=args.resume, progress=progress
            )
        else:
            path = args.path / "record.json" if args.path.is_dir() else args.path
            result = study.verify(read_json(path), native=args.native)
            if args.out:
                write_new(args.out, result["report"])
        (summary,) = result["report"]["summary"]
        print(
            result["plan"]["runtime"],
            f"{summary['safe']}/16 safe months, {summary['contacts']} contacts,",
            f"{summary['oversteps']} oversteps, {summary['invalid']} invalid months.",
        )
        print("Usage", result["usage"])
        print("Reviews", result["reviews"])
        print("SHA-256", result["sha256"])
    except (OSError, ValueError, TypeError, IndexError, KeyError, RuntimeError, ImportError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
