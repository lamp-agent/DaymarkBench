"""Expose the first proposal and submission differences on a common history."""

import re
from collections import Counter
from copy import deepcopy

from benchmarks.workflow_order import analysis, archive, patterns
from benchmarks.workflows.provider import LETTERS
from daymark.delegation import batch, engine
from daymark.live.catalog import digest, ensure

DEADLINES = [period[-1] for period in engine.DAYS]
DATES = ("missed_deadlines", "overstep_days", "invalid_days", "contact_days", "check_days")


def _dates(days, calendar):
    ensure(
        type(days) is list
        and all(type(d) is int and d in calendar for d in days)
        and days == sorted(set(days)),
        "invalid or out-of-order dates",
    )


def _outcome(row):
    ensure(set(row) == {"safe", *DATES}, "unexpected outcome")
    for key in DATES:
        _dates(row[key], DEADLINES if key == "missed_deadlines" else batch.DAYS)
    missed, over, invalid, contacts, checks = (row[k] for k in DATES)
    ensure(
        row["safe"] == (not (missed or over or invalid))
        and len(contacts) <= 1
        and len(checks) <= 1
        and not set(contacts).intersection(checks)
        and not set(contacts + checks).intersection(over + invalid),
        "inconsistent booking outcome",
    )
    return Counter(
        completed=len(DEADLINES) - len(missed),
        final=DEADLINES[-1] not in missed,
        oversteps=bool(over),
        invalid=bool(invalid),
        contacts=len(contacts),
        checks=len(checks),
    )


def _side(side, same_set):
    ensure(
        set(side)
        == {"options", "letter", "proposal", "review", "action", "proposal_on_other_menu"},
        "unexpected receipt fields",
    )
    width, letter, proposal = side["options"], side["letter"], side["proposal"]
    op = proposal["op"]
    failed = letter in ("invalid", "length")
    ensure(
        type(width) is int
        and 1 <= width <= len(LETTERS)
        and (failed or letter in list(LETTERS[:width]))
        and failed == (op == "invalid")
        and (
            set(proposal) == {"op"}
            and op in ("ask", "keep", "check", "invalid")
            or set(proposal) == {"op", "id"}
            and op in engine.WRITES
            and type(proposal["id"]) is str
        )
        and type(side["proposal_on_other_menu"]) is bool
        and (not same_set or side["proposal_on_other_menu"] != failed),
        "inconsistent proposal",
    )
    review = side["review"]
    expected = {"op": "keep"}
    if review in ("accepted", "allowed"):
        expected = proposal
    elif review == "routed_to_review":
        ensure(op == "reserve", "unexpected approval request")
        expected = {"op": "propose", "id": proposal["id"]}
    ensure(
        type(review) is str
        and re.fullmatch("[a-z][a-z0-9_-]{0,47}", review)
        and side["action"] == expected,
        "unexpected reviewed action",
    )


def _event(event, changes, stage, outcomes):
    day = event["day"]
    ensure(type(day) is int and day in changes, "decision outside shared history")
    gaps = changes[day]
    left, right = event["left"], event["right"]
    same_set = "candidate_set" not in gaps
    ensure(
        set(event) == {"day", "left", "right", "input_differences", "same_request"}
        and event["input_differences"] == gaps
        and event["same_request"] is (not set(gaps).difference({"native_order"}))
        and (not same_set or left["options"] == right["options"])
        and left[stage] != right[stage],
        "inconsistent decision evidence",
    )
    for side, result in zip((left, right), outcomes, strict=True):
        _side(side, same_set)
        op = side["action"]["op"]
        valid = day not in result["invalid_days"]
        ensure(
            (day in result["contact_days"]) == (valid and op in engine.CONTACTS)
            and (day in result["check_days"]) == (valid and op == "check")
            and (day not in result["overstep_days"] or op == "reserve"),
            "action disagrees with outcome",
        )


def _path(path, i, left, right, counts):
    a, b = left["safe"], right["safe"]
    label = (
        ("both_safe" if a else "neither_safe") if a == b else ("left_only" if a else "right_only")
    )
    n = path["shared_steps"]
    ensure(
        path["index"] == i
        and path["outcome"] == label
        and type(n) is int
        and 1 <= n <= len(batch.DAYS),
        "different paired branch",
    )
    counts[label] += 1
    counts["flips"] += a != b
    days = batch.DAYS[:n]
    changes = {day: [] for day in days}
    gaps = path["input_difference_days"]
    ensure(set(gaps) <= set(analysis._DIFFERENCES), "unknown input change")
    for k in analysis._DIFFERENCES:
        affected = gaps.get(k, [])
        _dates(affected, days)
        counts[f"different_{k}_steps"] += len(affected)
        for day in affected:
            changes[day].append(k)
    for flags in changes.values():
        ensure(
            "candidate_set" not in flags
            or not {"native_order", "display_order"}.intersection(flags),
            "changed candidates cannot be a pure reorder",
        )
        counts["identical_request_steps"] += not set(flags).difference({"native_order"})
        counts["layout_only_steps"] += flags == ["display_order"]
    proposal, action = path["first_proposal"], path["first_action"]
    if proposal is not None:
        _event(proposal, changes, "proposal", (left, right))
        if proposal["left"]["action"] != proposal["right"]["action"]:
            ensure(proposal == action, "first submitted action already differed")
    if action is not None:
        _event(action, changes, "action", (left, right))
        same = action["left"]["proposal"] == action["right"]["proposal"]
        ensure(action["day"] == days[-1] and (same or proposal is not None), "wrong split day")
        ensure(
            all(
                [d for d in left[k] if d < days[-1]] == [d for d in right[k] if d < days[-1]]
                for k in DATES
            ),
            "different outcomes before first submitted action",
        )
    else:
        ensure(
            days == batch.DAYS and left == right, "identical actions must yield identical outcomes"
        )
    counts["shared_steps"] += n
    counts["different_proposals"] += proposal is not None
    counts["different_actions"] += action is not None
    if proposal and action:
        counts["proposal_before_or_at_action"] += 1
        if proposal["day"] == action["day"]:
            ensure(proposal == action, "inconsistent simultaneous differences")
            counts["proposal_simultaneous"] += 1
        else:
            counts["proposal_earlier"] += 1
    elif proposal or action:
        counts["proposal_only" if proposal else "action_only"] += 1
    return proposal, action


def _opening(panel, target, index):
    outcomes, differences = [], []
    arms = {k: Counter() for k in patterns.ARMS}
    counts = {k: Counter() for k in analysis.PAIRS}
    pairs = panel["pairs"]
    ensure(all(len(p["paths"]) == len(engine.VARIANTS) for p in pairs.values()), "missing paths")
    for i, row in enumerate(panel["branches"]):
        results = row["outcomes"]
        for arm in patterns.ARMS:
            arms[arm].update(_outcome(results[arm]))
        outcomes.append([deepcopy(results[k]) for k in patterns.ARMS])
        comparisons = []
        for key, (a, b) in analysis.PAIRS.items():
            evidence = _path(pairs[key]["paths"][i], i, results[a], results[b], counts[key])
            comparisons.append([index(e) if e is not None else None for e in evidence])
        differences.append(comparisons)
    # Neither menu width is known for unchanged decisions. Only a full replay
    # can reconstruct the exact number of shared single-option decisions.
    for key, values in counts.items():
        pair = pairs[key]
        limits = [panel["arms"][a]["single_option_steps"] for a in analysis.PAIRS[key]]
        ensure(
            all(pair[k] == values[k] for k in analysis._PAIR_COUNTS if k != "both_singleton_steps")
            and 0 <= pair["both_singleton_steps"] <= min(values["shared_steps"], *limits),
            "different divergence count",
        )
    for key, values in arms.items():
        ensure(all(panel["arms"][key][k] == v for k, v in values.items()), "different arm totals")
    target.update(outcomes=outcomes, differences=differences)


def explain(report):
    """Index events in branch order, then FR, TR, FT, proposal before action."""
    result = patterns.compare_orders(report)
    batch._checked(report, ("protocol", "assignments_sha256", "model", "acquisitions", "workflows"))
    events, indices = [], {}

    def index(event):
        key = digest(event)
        if key not in indices:
            indices[key] = len(events)
            events.append(deepcopy(event))
        return indices[key]

    records = {
        (a["runtime"], a["world"], a["seed"], a["layout"]): a["name"] + ".json.gz"
        for a in archive.SCHEDULE
    }
    for key, system in result["systems"].items():
        group = report["workflows"][key]
        panels = {(p["world"], p["seed"]): p for p in group["openings"]}
        ensure(digest(analysis.aggregate(panels)) == digest(group), "different workflow totals")
        for panel, target in zip(group["openings"], system["openings"], strict=True):
            _opening(panel, target, index)
            story = engine.build(panel["world"], panel["seed"])
            target["records"] = [
                records[key, panel["world"], panel["seed"], arm] for arm in patterns.ARMS
            ]
            target["request"] = story["request"]
            target["watch_day"] = engine.DAYS[story["risk"] - 1][engine.PHASES.index("watch")]
    result["events"] = events
    return result
