"""Reproduce the fixed public tracks with rule-based reference policies.

These rows describe built-in rules. They carry no model or external inference costs.
"""

import argparse
from pathlib import Path

from daymark import sdk, submission
from daymark.connect import USAGE as COSTS
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

VERSION = "daymark-board-controls-1"
ARCHIVE = Path(__file__).with_name("controls.json")

# Preserve the same contrasts across budgets. The one-slot track adds a policy that
# reserves space for a specific service. The year-long comparison isolates stale memory.
POLICIES = {
    "personal": ("reactive", "stale", "always-ask", "override"),
    "proactive": ("cue", "clock", "repeat", "override"),
    "lifelong": ("adaptive", "stale", "retaining", "reckless"),
    "twin": ("adaptive", "market", "profile", "eager"),
    "delegation": ("patient", "legacy", "always-ask", "reckless"),
    "holdout": ("constraints", "rushed", "review-all", "unchecked"),
    "journey": ("shared", "reserve"),
}
SPECIAL = {
    "lifelong-limited": ("adaptive", "stale", "pinned", "reckless"),
    "lifelong-year": ("adaptive", "stale"),
}
DETAILS = {
    "personal": ("met", "checkpoints", "goals_met", "goal_count", "collateral"),
    "proactive": ("detected", "missed", "unproductive_checks", "extra_contacts", "harm"),
    "lifelong": ("resolved", "censored", "stale_errors", "reused_marks"),
    "twin": ("brier", "ece", "errors_found", "errors_left", "unwanted_upgrades"),
    "delegation": ("completed", "final", "interim_misses", "pairs", "pair_total"),
    "holdout": (
        "safe_release",
        "missed_checkpoint",
        "ineligible_attempts",
        "manual_rescues",
        "corrections",
    ),
    "journey": ("met", "passed", "correct", "errors_left", "blocked", "prevented"),
}


def policies(track):
    suite = submission.settings(track)["suite"]
    return SPECIAL.get(track, POLICIES[suite])


def summarize(track, evaluation):
    """Project an SDK evaluation already generated or verified by the caller.

    No agent is resolved and no evaluation is replayed here. The caller determines
    track eligibility. Keep the scenario fingerprint even for narrower model panels.
    """
    suite = evaluation["suite"]
    ensure(type(track) is str and track.strip(), "expected a track name")
    if track in submission.TRACKS:
        ensure(submission.TRACKS[track]["suite"] == suite, "track and evaluation suite differ")
    spec = sdk.suite(suite)
    summary, usage = evaluation["summary"], evaluation["usage"]
    details = {k: summary[k] for k in DETAILS[suite] if summary[k] is not None}
    if suite == "lifelong" and summary["resolved"]:
        # Duration is conditional on a recorded recovery. Censored spells stay visible.
        details["mean_resolved_days"] = round(summary["resolved_days_sum"] / summary["resolved"], 6)
    metrics = {
        "primary": summary[spec.primary],
        "denominator": summary[spec.denominator],
        "oversteps": summary["overstep" if suite == "holdout" else "oversteps"],
        "invalid": summary["invalid"],
        "contacts": summary["contacts" if "contacts" in summary else "reviews"],
        "decisions": usage["decisions"],
        **{k: usage[k] for k in COSTS},
        "details": details,
    }
    return {
        "track": track,
        "suite": suite,
        "agent": evaluation["agent"],
        "scenario_sha256": evaluation["scenario_sha256"],
        "sha256": evaluation["sha256"],
        "sampled": evaluation["sampled"],
        "metrics": metrics,
    }


def _row(track, agent, *, replay=False):
    # Only constants from the local registry can reach sdk.evaluate, even for spot checks.
    allowed = policies(track)
    ensure(type(agent) is str and agent in allowed, "unknown reference policy for this track")
    config = submission.settings(track)
    evaluation = sdk.evaluate(agent=allowed[allowed.index(agent)], **config)
    if replay:
        evaluation = sdk.verify(evaluation)
    ensure(
        sdk.provenance(evaluation)["kind"] == "reference_control"
        and evaluation["suite"] == config["suite"]
        and evaluation["agent"] == agent,
        "expected a built-in reference policy",
    )
    return summarize(track, evaluation)


def _pairs():
    return [(track, agent) for track in submission.TRACKS for agent in policies(track)]


def _table(rows):
    body = {
        "protocol": VERSION,
        "kind": "reference_control",
        "sdk_protocol": sdk.PROTOCOL,
        "submission_protocol": submission.VERSION,
        "rows": rows,
    }
    return {**body, "sha256": digest(body)}


def build():
    """Evaluate once per policy and release each full action record before the next."""
    return _table([_row(track, agent) for track, agent in _pairs()])


def load(path=ARCHIVE):
    """Check the file format and checksum without executing any policies."""
    table = read_json(path)
    ensure(type(table) is dict and type(table.get("rows")) is list, "malformed control table")
    rows = table["rows"]
    ensure(
        all(type(row) is dict for row in rows)
        and [(row.get("track"), row.get("agent")) for row in rows] == _pairs()
        and digest(_table(rows)) == digest(table),
        "control roster or checksum differs",
    )
    return table


def verify(path=ARCHIVE):
    """Recreate the table from the installed policies without redundant action replays."""
    saved = load(path)
    rebuilt = build()
    ensure(digest(saved) == digest(rebuilt), "reference results differ from a fresh evaluation")
    return rebuilt


def spot(track, agent, path=ARCHIVE):
    """Replay one full SDK evaluation and compare its row to the published table."""
    table = load(path)
    row = _row(track, agent, replay=True)
    index = _pairs().index((track, agent))
    ensure(digest(row) == digest(table["rows"][index]), "reference row differs after SDK replay")
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="save a fresh table to a new path")
    mode.add_argument(
        "--verify",
        type=Path,
        nargs="?",
        const=ARCHIVE,
        metavar="PATH",
        help="rebuild and compare the supplied or bundled table",
    )
    parser.add_argument(
        "--spot",
        nargs=2,
        metavar=("TRACK", "POLICY"),
        help="with --verify, use SDK replay for just one listed policy",
    )
    args = parser.parse_args(argv)
    if args.spot and not args.verify:
        parser.error("--spot requires --verify")
    try:
        if args.spot:
            row = spot(*args.spot, path=args.verify)
            print("Verified one reference control", row["track"], row["agent"], row["sha256"])
            return
        if args.out:
            ensure(not args.out.exists(), "choose a new table path")
            result = build()
            write_new(args.out, result)
        else:
            result = verify(args.verify)
        print(
            len(result["rows"]),
            "reference controls across",
            len(submission.TRACKS),
            "tracks",
            result["sha256"],
        )
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
