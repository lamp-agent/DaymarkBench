"""Produce or independently recompute the complete planned Digest report."""

from argparse import ArgumentParser
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from .study import study

RESULTS = Path(__file__).with_name("results.json")


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--verify", nargs="?", type=Path, const=RESULTS, metavar="FILE")
    group.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        report = study()
        if args.verify:
            ensure(digest(read_json(args.verify)) == digest(report), "results differ")
            print("Verified optimal policies, action tapes, baselines and prior shifts.")
        else:
            write_new(args.out, report)
        for mode, curve in report["curves"].items():
            print(mode, " ".join(f"{r['success']}/{r['contacts']}" for r in curve))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
