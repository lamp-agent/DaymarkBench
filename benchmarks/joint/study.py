"""Recompute the published joint-outcome comparison, online only with --fetch."""

import argparse
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import analysis, source

VERSION = "joint-writing-v1"
RESULTS = Path(__file__).with_name("results.json")
ATTRIBUTION = "Noy and Zhang (2023), doi:10.1126/science.adh2586, https://osf.io/xd7qw/"


def build(arithmetic):
    data = {
        "protocol": VERSION,
        "study": ATTRIBUTION,
        "files": source.HASHES,
        "arithmetic": arithmetic,
        "summary": analysis.summarize(arithmetic),
    }
    return {**data, "sha256": digest(data)}


def recompute(directory):
    primary, all_graders = source.paired(directory)
    return build(analysis.collect(primary, all_graders))


def verify(report):
    ensure(type(report) is dict, "expected a report")
    replay = build(report["arithmetic"])
    ensure(digest(replay) == digest(report), "score or checksum mismatch")
    return replay


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group()
    src.add_argument("--source", type=Path, help="local folder of six original files")
    src.add_argument("--fetch", action="store_true", help="read six OSF files in memory")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new aggregate report from --fetch or --source")
    mode.add_argument("--verify", type=Path, nargs="?", const=RESULTS, metavar="FILE")
    args = p.parse_args(argv)
    if not (args.verify or args.source or args.fetch):
        p.error("writing results needs --source or --fetch")
    try:
        if args.out and args.out.exists():
            p.error("output file exists")
        fresh = args.source is not None or args.fetch
        if args.verify:
            result = verify(read_json(args.verify))
            if fresh:
                ensure(digest(result) == digest(recompute(args.source)), "source replay differs")
        else:
            result = verify(recompute(args.source))
            write_new(args.out, result)
        print(
            "Recomputed from the six source files."
            if fresh
            else "Verified aggregate arithmetic and solved the primary graphs. Use --source or --fetch to check the original observations."
        )
        primary = result["summary"]["grid"][analysis.PRIMARY]
        print(
            f"{primary['n']} writers. Control {primary['control']}, encouraged {primary['treated']}."
        )
        print(
            f"Reported minutes saved {primary['minutes']:.4f}, grade difference {primary['grade']:+.4f}."
        )
        for key in ("report", "page", "both", "either"):
            r = result["summary"]["clocks"][key]
            print(
                f"Common sample {r['n']} {key:<7} {r['lo']:.3%} to {r['hi']:.3%}, independent {r['independent']:.3%}"
            )
    except (ArithmeticError, OSError, TypeError, KeyError, ValueError, IndexError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
