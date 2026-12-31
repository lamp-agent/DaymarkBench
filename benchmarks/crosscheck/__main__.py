"""Independently replay a delegation-1 recording or check the differential study."""

import argparse
import json
from pathlib import Path

from .audit import read, verify


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python -m benchmarks.crosscheck", description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "file", type=Path, nargs="?", metavar="FILE", help="compact delegation-1 recording"
    )
    mode.add_argument(
        "--verify", action="store_true", help="reproduce the frozen differential study"
    )
    cli.add_argument("--index", type=int, help="zero-based tape corresponding to --trace")
    cli.add_argument(
        "--trace", type=Path, help="also check the expanded trace exported for --index"
    )
    cli.add_argument("--json", action="store_true", help="print complete verified counts as JSON")
    args = cli.parse_args(argv)
    if (args.trace is None) != (args.index is None) or (args.verify and args.trace is not None):
        cli.error("use --trace and --index together with FILE")
    try:
        if args.verify:
            from .study import verify_study

            result = verify_study()
            note = (
                f"Matched {result['months']} months, {result['decision_pairs']} decision pairs and "
                f"{result['summary_cells']} summary cells. Both graders rejected "
                f"{len(result['mutations_rejected_by_both'])} altered recordings."
            )
        else:
            result = verify(
                read(args.file), trace=read(args.trace) if args.trace else None, index=args.index
            )
            cells = len(result["summary"])
            note = (
                f"Verified {result['months']} months, {result['decisions']} decisions and "
                f"{cells} summary {'cell' if cells == 1 else 'cells'}. Recording SHA-256 {result['sha256']}"
            )
        print(json.dumps(result, indent=2) if args.json else note)
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
