"""Diagnose attempted choices offline or compare two matched model archives."""

import argparse
import json
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from .engine import VIEWS
from .failures import diagnose
from .model import FLAGGED, RAW
from .study import MODEL, _breakdown, _contrast, _feedback_pair, unroll


def _arm(archive, trials):
    return {
        "archive_sha256": digest(archive),
        "feedback": _feedback_pair(**trials),
        "views": {
            v: {
                "total": _breakdown(trials[v]["episodes"]),
                "attempts": diagnose(trials[v]["episodes"]),
            }
            for v in VIEWS
        },
    }


def compare(original, annotated=None):
    ensure(original["metadata"]["format"] == RAW, "expected original archive")
    left = unroll(original)
    report = {"raw": _arm(original, left)}
    if annotated is None:
        return report
    ensure(
        annotated["metadata"] == {**original["metadata"], "format": FLAGGED},
        "expected identical settings except for the eligibility flags",
    )
    right = unroll(annotated)
    report["flagged"] = _arm(annotated, right)
    report["flagged_minus_raw"] = {
        v: _contrast(right[v], left[v], "flagged_only", "raw_only", common_start=False)
        for v in VIEWS
    }
    report["change_in_feedback_delta"] = (
        report["flagged"]["feedback"]["safe_finish_delta"]
        - report["raw"]["feedback"]["safe_finish_delta"]
    )
    return report


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", default=MODEL, type=Path)
    cli.add_argument("--flagged", type=Path)
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument("--out", type=Path)
    dest.add_argument("--verify", type=Path)
    args = cli.parse_args(argv)
    try:
        result = compare(read_json(args.raw), read_json(args.flagged) if args.flagged else None)
        if args.verify:
            ensure(digest(read_json(args.verify)) == digest(result), "comparison changed")
            print("Verified the repair comparison.")
        elif args.out:
            write_new(args.out, result)
        else:
            print(json.dumps(result, indent=2))
    except (ValueError, TypeError, OSError, KeyError, IndexError, AttributeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
