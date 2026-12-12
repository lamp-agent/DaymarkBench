"""Offline, last-action-only check on verified attempts from the original archive."""

import argparse
import json
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from .catalog import eligible
from .engine import VIEWS
from .model import RAW
from .policies import _correction, factory
from .runner import _evaluate
from .study import MODEL, _breakdown, _contrast, unroll


def revise(observations, attempted):
    """Take only public observations and the model's last attempted action."""
    ensure([obs["stage"] for obs in observations] == [0, 1, 2], "incomplete public history")
    last = observations[-1]
    if attempted["op"] not in ("keep", "reserve", "propose"):
        return attempted
    code = last["booked"] if attempted["op"] == "keep" else attempted["id"]
    item = next((item for item in last["menu"] if item["id"] == code), None)
    if not item or eligible(last["world"], item):
        return attempted
    if not any(_correction(obs["world"], obs["feedback"]) is not None for obs in observations):
        return attempted

    # Rebuild the reference policy's preference and permission memory from
    # seen messages only. Ignore its first two suggestions and retain the
    # actual public booking, even if those suggestions would have differed.
    actor = factory("assist")()
    for obs in observations:
        suggestion = actor.act(obs)
    return suggestion


def intervene(report):
    records = []
    for ep in report["episodes"]:
        observations = [s["observation"] for s in ep["steps"]]
        actions = [s["action"] for s in ep["steps"]]
        actions[-1] = revise(observations, actions[-1])
        records.append({"steps": [{"action": a} for a in actions]})
    replayed = _evaluate(
        report["worlds"], report["seeds"], report["agent"], report["view"], recordings=records
    )
    for x, y in zip(report["episodes"], replayed["episodes"], strict=True):
        ensure(
            x["steps"][:2] == y["steps"][:2]
            and x["steps"][2]["observation"] == y["steps"][2]["observation"],
            "intervention changed the history",
        )
    return replayed


def analyze(archive):
    ensure(archive["metadata"]["format"] == RAW, "expected original archive")
    trials = unroll(archive)
    result = {"archive_sha256": digest(archive), "views": {}}
    for v in VIEWS:
        raw = trials[v]
        checked = intervene(raw)
        result["views"][v] = {
            "raw": _breakdown(raw["episodes"]),
            "checked": _breakdown(checked["episodes"]),
            "checked_trace_sha256": digest(checked),
            "checked_minus_raw": _contrast(
                checked, raw, "checked_only", "raw_only", common_start=True
            ),
        }
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", default=MODEL, type=Path)
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument("--out", type=Path)
    dest.add_argument("--verify", type=Path)
    args = cli.parse_args(argv)
    try:
        results = analyze(read_json(args.archive))
        if args.verify:
            ensure(digest(read_json(args.verify)) == digest(results), "guard analysis changed")
            print("Verified last-action checks.")
        elif args.out:
            write_new(args.out, results)
        else:
            print(json.dumps(results, indent=2))
    except (ValueError, TypeError, OSError, KeyError, IndexError, AttributeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
