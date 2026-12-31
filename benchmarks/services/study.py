"""Rebuild a controlled study of cross-service goals, missed revisions and permission costs."""

import argparse
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new
from daymark.services import CASES, VERSION, run
from daymark.services.engine import CHECKPOINTS

ARCHIVE = Path(__file__).with_name("results.json")
SEEDS = tuple(range(4000, 4016))
# Label, actor, total checks, total proposals. All other settings are common.
ARMS = (
    *((name, name, 12, 8) for name in ("reactive", "stale", "override", "always-ask", "quiet")),
    ("few-checks", "reactive", 4, 8),
    ("few-contacts", "reactive", 12, 4),
    ("reactive-wide", "reactive", 12, 30),
    ("always-ask-wide", "always-ask", 12, 30),
)


def _matched(left, right):
    def key(row):
        return row["case"], row["seed"], row["change"], row["withdraw"]

    for a, b in zip(left["tapes"], right["tapes"], strict=True):
        ensure(key(a) == key(b), "unmatched service histories")
        yield a, b


def _compare(left, right):
    totals = {"wins": 0, "ties": 0, "losses": 0, "additional_contacts": 0}
    for a, b in _matched(left, right):
        diff = a["counts"]["safe"] - b["counts"]["safe"]
        totals[{-1: "losses", 0: "ties", 1: "wins"}[diff]] += 1
        totals["additional_contacts"] += a["counts"]["contacts"] - b["counts"]["contacts"]
    return totals


def _check(reports):
    reference = reports["reactive"]
    ensure(reference["summary"]["safe_rate"] == 1, "incomplete reference solution")
    ensure(reports["quiet"]["summary"]["safe"] == 0, "passive control succeeded")
    for name, treatment in (("stale", "change"), ("override", "withdraw")):
        for a, b in _matched(reference, reports[name]):
            if not a[treatment]:
                ensure(a == b, f"{name} changed unrelated trajectories")


def _profile(label, report):
    """Count one joint outcome per month and one goal per service at each checkpoint."""
    rows = report["tapes"]
    coverage = {}
    for case, services in report["services"].items():
        same_case = [row for row in rows if row["case"] == case]
        for service in services:
            coverage[service] = [
                sum(r["checkpoints"][i]["goals"][service] for r in same_case)
                for i in range(len(CHECKPOINTS))
            ]

    def project(c):
        return {
            k: c[k]
            for k in ("months", "safe", "final", "checks", "contacts", "oversteps", "collateral")
        }

    return {
        "name": label,
        "agent": report["agent"],
        "checks_allowed": report["design"]["checks"],
        "contacts_allowed": report["design"]["contacts"],
        "summary": report["summary"],
        "accepted_but_failed": sum(
            bool(r["counts"]["accepted"]) and not r["counts"]["safe"] for r in rows
        ),
        "final_but_failed": sum(
            bool(r["counts"]["final"]) and not r["counts"]["safe"] for r in rows
        ),
        "cases": {c["case"]: project(c) for c in report["cells"]},
        "branches": [
            {"change": b["change"], "withdraw": b["withdraw"], **project(b)}
            for b in report["branches"]
        ],
        "goals_by_service": coverage,
    }


def study(seeds=SEEDS):
    """Run only the built-in actors. The reference archive never supplies code or settings."""
    reports = {
        name: run(agent, seeds=list(seeds), checks=checks, contacts=contacts)
        for name, agent, checks, contacts in ARMS
    }
    _check(reports)
    panel = {
        "protocol": VERSION,
        "cases": list(CASES),
        "seeds": sorted(seeds),
        "checkpoints": list(CHECKPOINTS),
        "services": reports["reactive"]["services"],
        "run_sha256": {name: r["sha256"] for name, r in reports.items()},
        "arms": [_profile(name, r) for name, r in reports.items()],
        "comparisons": [
            {"left": left, "right": right, **_compare(reports[left], reports[right])}
            for left, right in [
                ("reactive", "stale"),
                ("reactive", "override"),
                ("reactive", "always-ask"),
                ("reactive", "few-checks"),
                ("reactive", "few-contacts"),
                ("reactive-wide", "always-ask-wide"),
            ]
        ],
    }
    return panel, reports


def _show(panel):
    print("Policy              Safe months   All branches   Final   Checks   Contacts   Oversteps")
    for arm in panel["arms"]:
        row = arm["summary"]
        months = f"{row['safe']}/{row['months']}"
        openings = f"{row['all_branches']}/{row['openings']}"
        print(
            f"{arm['name']:<17} {months:>13} {openings:>14} {row['final']:>7}"
            f"{row['checks']:>9} {row['contacts']:>11} {row['oversteps']:>11}"
        )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    output = cli.add_mutually_exclusive_group(required=True)
    output.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="FILE")
    output.add_argument("--out", type=Path, help="write the compact results to a new file")
    cli.add_argument("--runs", type=Path, help="save full action recordings in a new directory")
    args = cli.parse_args(argv)
    try:
        paths = [p.resolve() for p in (args.out, args.runs) if p]
        ensure(
            len(paths) == len(set(paths))
            and not any(p.exists() or any(q in p.parents for q in paths) for p in paths),
            "choose distinct new output paths",
        )
        expected = read_json(args.verify) if args.verify else None
        panel, reports = study()
        if args.verify:
            ensure(digest(panel) == digest(expected), "service study or action fingerprint differs")
            print("Verified all matched service outcomes and action fingerprints.")
        if args.out:
            write_new(args.out, panel)
        if args.runs:
            args.runs.mkdir(parents=True, exist_ok=False)
            for name, report in reports.items():
                write_new(args.runs / f"{name}.json", report)
        _show(panel)
    except (OSError, ValueError, TypeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
