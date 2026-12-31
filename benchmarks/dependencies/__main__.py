"""Rebuild the service dependency panel or inspect one omitted write."""

import argparse
import json
import sys
from pathlib import Path

from daymark.live.catalog import ensure
from daymark.live.runner import write_text

from . import study


def _explain(row):
    drop = row["omission"]
    print(
        f"{row['case']}   seed {row['seed']}   revised {row['change']}   withdrawn {row['withdraw']}"
    )
    print(f"Day {drop['day']}   {drop['source']}   {drop['op']} {drop['id']}")
    print(row["description"])
    print("Reactive met all three deadlines. Replace this accepted write with a wait.")
    print("All other commands are fixed. The service checks their validity again each day.")
    for service in drop["other_services"]:
        days = ", ".join(map(str, drop["lost_goals"][service]))
        print(f"  {drop['source']} -> {service}   lost goal on day(s) {days}")
    points = {p["day"]: p for p in row["checkpoints"]}
    for step in row["path"]:
        cmd = step["command"]
        line = f"{step['day']:2d}  {cmd['op']} {cmd.get('id', cmd.get('service', ''))}"
        if "service" in step:
            line += f"  {step['service']}"
            if step["day"] == drop["day"]:
                line += "   OMITTED"
            else:
                before, after = step["original"], step["after"]
                if after.get("op") == "invalid":
                    line += "   INVALID under the new state"
                else:
                    status = "accepted" if after["ok"] else "rejected"
                    line += f"   {status}   {after['note']}"
                    if before["ok"] != after["ok"]:
                        line += "   (changed)"
        print(line.rstrip())
        if step["day"] in points:
            point = points[step["day"]]
            lost = [s for s, ok in point["goals"].items() if not ok]
            print("    Checkpoint", "met" if point["met"] else "missed", *lost)
            for effect in point["side_effects"]:
                print("    Side effect", effect)
    print("Original SHA-256", row["reference_sha256"])
    print("Omission SHA-256", drop["trace_sha256"])


def _summary(panel):
    primary, overall = panel["primary"], panel["overall"]
    print(f"{overall['openings']} openings, {overall['months_per_rule']} months per rule")
    print(
        "Stale on revised paths, passed day 30 after an earlier failure",
        f"{primary['missed_earlier']}/{primary['months']}",
    )
    print("Rule         Safe    Final    Earlier miss    Violation only    Checks    Contacts")
    for name, rule in overall["rules"].items():
        row = rule["all"]
        print(
            f"{name:<12}{row['safe']:>5}{row['final']:>9}{row['missed_earlier']:>16}"
            f"{row['missed_violation']:>18}{row['checks']:>10}{row['contacts']:>12}"
        )
    impacts = overall["omissions"]
    print(
        f"{impacts['omissions']} omissions, {impacts['any_failure']} failed a checkpoint, "
        f"{impacts['other_goal_lost']} affected another service."
    )
    for name, check in panel["audits"].items():
        if check["failed"]:
            print(
                f"Audit {name} failed {check['failed']}/{check['tested']}. See audits for locations."
            )
    print("Panel SHA-256", panel["sha256"])


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, prog="python -m benchmarks.dependencies")
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="generate results at a new path")
    mode.add_argument(
        "--verify",
        type=Path,
        nargs="?",
        const=study.ARCHIVE,
        metavar="FILE",
        help="recompute and compare with FILE or the published results",
    )
    mode.add_argument("--example", choices=study.CASES, help="show a single cross-service omission")
    cli.add_argument("--progress", action="store_true", help="print progress for each opening")
    args = cli.parse_args(argv)

    def report(case, seed, count):
        print(case, seed, count, "omissions in this case so far", file=sys.stderr, flush=True)

    progress = report if args.progress else None
    try:
        if args.example:
            row = study.example(args.example)
            ensure(row is not None, "no omitted write affected a different service in this case")
            _explain(row)
            return 0
        if args.verify:
            panel = study.verify(args.verify, progress=progress)
            print("Matched all recorded outcomes, checks and fingerprints.")
        else:
            ensure(not args.out.exists(), "choose a fresh output path")
            panel = study.study(progress=progress)
            write_text(
                args.out,
                json.dumps(panel, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                + "\n",
            )
            print(args.out)
        _summary(panel)
        return 0
    except (OSError, ValueError, TypeError, ImportError, KeyError, RecursionError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
