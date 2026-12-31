"""Rebuild public score rows and the offline interactive report."""

import argparse
from pathlib import Path

from .site import site


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new static site directory")
    mode.add_argument("--verify", type=Path, help="compare every byte with a fresh offline build")
    cli.add_argument(
        "--complete",
        action="store_true",
        help="require the full model panel and both sets of runtime results",
    )
    args = cli.parse_args(argv)
    try:
        board = site(args.out or args.verify, verify=bool(args.verify), complete=args.complete)
        print(
            "Verified" if args.verify else "Built", len(board["rows"]), "entries", board["sha256"]
        )
        return 0
    except (KeyError, IndexError, ValueError, TypeError, OSError, RuntimeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
