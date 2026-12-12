"""Recompute matched retest results from the pinned Twin-2K-500 cache."""

import argparse
import json
from pathlib import Path

from benchmarks.twins.source import load
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from .analysis import analyze

RESULT = Path(__file__).with_name("results.json")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, required=True)
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument("--verify", action="store_true")
    dest.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    if args.out and args.out.exists():
        cli.error("choose a new output path")
    result = analyze(load(args.cache))
    if args.verify:
        ensure(digest(result) == digest(read_json(RESULT)), "retest study changed")
        print("Verified the planned rankings, forced feedback branches and paired results.")
    elif args.out:
        write_new(args.out, result)
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
