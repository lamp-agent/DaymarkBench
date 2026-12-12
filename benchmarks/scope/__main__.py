"""Recompute the cross-request survey comparison from two verified local files."""

import argparse
import json
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from .analysis import analyze
from .source import load

RESULT = Path(__file__).with_name("results.json")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, required=True)
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument("--verify", action="store_true")
    dest.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.out and args.out.exists():
            cli.error("choose a new path")
        result = analyze(load(args.cache))
        if args.verify:
            ensure(digest(result) == digest(read_json(RESULT)), "scope results changed")
            print("Verified the cross-request counts, reassignments and participant intervals.")
        elif args.out:
            write_new(args.out, result)
        else:
            print(json.dumps(result, indent=2))
    except (ValueError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
