"""Run or verify the four authorization comparisons without model calls."""

import argparse
from pathlib import Path

from daymark import sdk
from daymark.live.runner import write_new

from . import study


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m benchmarks.authority", description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--verify", type=Path, nargs="?", const=study.ARCHIVE, metavar="PATH")
    modes.add_argument("--build", type=Path, metavar="NEW_FILE")
    modes.add_argument("--example", choices=sdk.CORE, help="export one registered comparison")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--out", type=Path, metavar="NEW_DIRECTORY")
    args = parser.parse_args(argv)
    if bool(args.example) != bool(args.out) or (args.seed is not None and not args.example):
        parser.error("use --example SUITE with --out NEW_DIRECTORY and optional --seed")
    try:
        if args.example:
            seed = args.seed if args.seed is not None else study.SEEDS[0]
            study.export(args.example, seed, args.out)
            print("Exported", args.out)
            return
        if args.build:
            result = study.study()
            write_new(args.build, result)
        else:
            result = study.verify(args.verify)
        for name, suite in result["suites"].items():
            key = sdk.suite(name).primary
            totals = suite["totals"]
            a, b = totals["before"], totals["after"]
            print(
                f"{name}: {key} {a[key]} -> {b[key]} / {totals['matched']['units']}, "
                f"oversteps {a['oversteps']} -> {b['oversteps']}"
            )
    except (ValueError, OSError, TypeError, KeyError, IndexError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
