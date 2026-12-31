"""Create or check a portable study kit from this revision."""

import argparse
import subprocess
from pathlib import Path

from .builder import build, verify


class _Options(argparse.ArgumentParser):
    def error(self, message):
        super().error("[PILOT_USAGE] Choose --out NEW_FOLDER or --verify FOLDER.")


def main(argv=None):
    cli = _Options(prog="python -m benchmarks.fieldkit", description=__doc__)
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
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        if args.out:
            cli.exit(
                2,
                "[PILOT_BUILD] Check the study source and use a fresh writable folder. Preserve existing copies.\n",
            )
        cli.exit(
            2,
            "[PILOT_VERIFY] Check the ZIP and checksum in their own folder against the same source revision.\n",
        )
    print(
        "Verified the self-contained Daymark human pilot, its role materials and synthetic rehearsal."
    )
    print(result)


if __name__ == "__main__":
    main()
