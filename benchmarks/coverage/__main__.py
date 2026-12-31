"""Inspect, reproduce or export a frozen panel of monthly Delegation paths."""

import argparse
from pathlib import Path

from . import study


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python -m benchmarks.coverage", description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--verify",
        nargs="?",
        const=study.ARCHIVE,
        metavar="DIR",
        type=Path,
        help="verify every path in the published or supplied catalog",
    )
    mode.add_argument(
        "--smoke",
        nargs="?",
        const=study.ARCHIVE,
        metavar="DIR",
        type=Path,
        help="check the index and replay the first shard of each world",
    )
    mode.add_argument(
        "--build", metavar="NEW_DIR", type=Path, help="rebuild all records in a new directory"
    )
    mode.add_argument(
        "--export",
        nargs=2,
        metavar=("WORLD", "SEED"),
        help="save one opening with its 16 recorded action tapes",
    )
    cli.add_argument("--out", type=Path, metavar="NEW_FILE", help="required for --export")
    args = cli.parse_args(argv)
    if bool(args.out) != bool(args.export):
        cli.error("use --export WORLD SEED and --out NEW_FILE together")
    try:
        if args.export:
            world, seed = args.export
            study.export(world, int(seed), args.out)
            print("Wrote", args.out)
            return
        if args.build:
            result = study.build(args.build)
        else:
            result = study.verify(args.verify or args.smoke, smoke=bool(args.smoke))
        counts = result["counts"]
        if args.smoke:
            replayed = sum(
                s["counts"]["paths"] for s in result["shards"] if s["seed_start"] == study.START
            )
            print(f"Smoke check: indexed {counts['paths']} paths, replayed {replayed} paths.")
        else:
            print(
                f"Checked {counts['paths']} paths and {counts['decisions']} decisions using both ledgers."
            )
        print(
            f"Catalog: {counts['openings']} matched openings, {counts['safe']} safe months, {counts['contacts']} contacts."
        )
        print(
            "The sixteen branches in an opening share a scenario. Do not treat them as independent users."
        )
    except (OSError, TypeError, ValueError, IndexError, KeyError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
