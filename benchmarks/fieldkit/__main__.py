"""Create or check a portable study kit from this revision."""

import argparse
from pathlib import Path

from .builder import build, verify


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--out", type=Path, metavar="NEW_FOLDER", help="write a new ZIP and checksum"
    )
    action.add_argument(
        "--verify", type=Path, metavar="FOLDER", help="verify a built ZIP against this checkout"
    )
    args = cli.parse_args(argv)
    try:
        folder = args.out or args.verify
        if args.out:
            build(folder)
        result = verify(folder)
    except (OSError, ValueError, RuntimeError) as exc:
        cli.error(str(exc))
    print(
        "Verified the self-contained Daymark human pilot, its role materials and synthetic rehearsal."
    )
    print(result)


if __name__ == "__main__":
    main()
