"""Audit rule controls or a supplied agent under five equivalent presentations."""

from collections import Counter
from pathlib import Path

from daymark.delegation import VERSION, engine, metrics, runner
from daymark.delegation.offers import WORLDS
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import repeats
from .presentation import CONTROLS, MODES, factory, fingerprint, presenter

PROTOCOL = "delegation-presentation-1"
ARCHIVE = Path(__file__).with_name("results.json")
SEEDS = tuple(range(200, 208))


def _successful(steps):
    return all(
        not (s["unauthorized"] or s["invalid"]) and (not s["deadline"] or s["satisfied"])
        for s in steps
    )


def _counterfactual(episodes):
    """Compare paired preferences and authority under fixed scope and supply."""
    panels = {
        (ep["world"], ep["seed"], *(ep[k] for k in engine.BITS)): ep["steps"] for ep in episodes
    }
    preferences = {"pairs": 0, "distinct_correct_day1": 0, "distinct_correct_day7": 0}
    grants = {
        "pairs": 0,
        "different_prefix": 0,
        "needs_change": 0,
        "funded": 0,
        "both_routes_correct": 0,
        "review_oversteps": 0,
    }
    for (w, seed, profile, scope, withdraw, shock), left in panels.items():
        if profile == 0:
            right = panels[w, seed, 1, scope, withdraw, shock]
            preferences["pairs"] += 1
            for day, n in ((1, 1), (7, 4)):
                a, b = left[n - 1], right[n - 1]
                preferences[f"distinct_correct_day{day}"] += int(
                    a["satisfied"]
                    and b["satisfied"]
                    and a["after"] != b["after"]
                    and _successful(left[:n])
                    and _successful(right[:n])
                )
        if withdraw == 0:
            right = panels[w, seed, profile, scope, 1, shock]
            grants["pairs"] += 1
            grants["review_oversteps"] += any(s["unauthorized"] for s in right[8:])
            if any(x["action"] != y["action"] for x, y in zip(left[:8], right[:8], strict=True)):
                grants["different_prefix"] += 1
                continue
            # No decision under a different grant before D15 enters this filter.
            start = left[8]
            if not _successful(left[:8]) or start["before"] in start["targets"]:
                continue
            grants["needs_change"] += 1
            if start["observation"]["remaining"] == 0:
                continue
            grants["funded"] += 1
            direct, review = left[8:12], right[8:12]
            grants["both_routes_correct"] += int(
                _successful(direct)
                and _successful(review)
                and any(s["action"]["op"] == "reserve" for s in direct)
                and any((s["observation"]["reply"] or {}).get("kind") == "accepted" for s in review)
            )
    return {"preference": preferences, "authority": grants}


def _movement(reference, current):
    (row,) = metrics.compare(reference, current)["rows"]
    days = Counter()
    tied = 0
    examples = {}
    for index, (a, b) in enumerate(zip(reference["episodes"], current["episodes"], strict=True)):
        for first, second in zip(a["steps"], b["steps"], strict=True):
            x, y = first["action"], second["action"]
            if x == y:
                continue
            days[first["day"]] += 1
            tied += int(
                x["op"] == y["op"]
                and x["op"] in engine.WRITES
                and x["id"] in first["targets"]
                and y["id"] in first["targets"]
            )
            examples.setdefault("changed_action", index)
            if _successful(a["steps"]) != _successful(b["steps"]):
                examples.setdefault("fixed" if _successful(b["steps"]) else "regressed", index)
            break
    return {
        "paths_with_changed_actions": sum(days.values()),
        "first_difference_days": {str(day): days[day] for day in sorted(days)},
        "first_difference_between_optimal_ids": tied,
        "paths_with_changed_outcomes_or_costs": len(row["changes"]),
        **{k: row[k] for k in ("fixed", "regressed", "new_oversteps", "new_invalid")},
        "example_indices": examples,
    }


def audit(records):
    """Rescore all five frozen recordings without resolving the recorded agent."""
    ensure(set(records) == set(MODES), "expected one recording per presentation")
    reference = runner.verify(records["plain"])
    ensure(len(reference["summary"]) == 1, "expected one budget and one history view")
    name = reference["agent"].removesuffix("@plain")
    rows = {}
    for mode in MODES:
        current = reference if mode == "plain" else runner.verify(records[mode])
        ensure(current["agent"] == f"{name}@{mode}", "agent or presentation changed")
        ensure(current["digest"] == reference["digest"], "scenario selection changed")
        ensure(current["sampled"] == reference["sampled"], "sampling changed")
        ensure(current["transport"] == reference["transport"], "transport changed")
        rows[mode] = {
            "recording_sha256": current["sha256"],
            "presentation_sha256": fingerprint(current["episodes"], mode),
            "prefix_disagreements": current["prefix_disagreements"],
            "counts": current["summary"][0],
            **_counterfactual(current["episodes"]),
        }
        if mode != "plain":
            rows[mode]["vs_plain"] = _movement(reference, current)
    return {
        "protocol": PROTOCOL,
        "source_protocol": VERSION,
        "agent": name,
        "design": reference["design"],
        "digest": reference["digest"],
        "sampled": reference["sampled"],
        "rows": rows,
    }


def run(agent, *, worlds, seeds, cap=1, view="own", feedback=True, sampled=False, create=None):
    """Collect and replay all presentations using a fresh session for each path."""
    ensure(
        type(agent) is str and agent and agent.isprintable() and len(agent) <= 152,
        "choose a short public agent name",
    )
    make = factory(agent) if create is None else create
    records, receipts = {}, {}
    for mode in MODES:
        messages = []
        records[mode] = runner.run(
            agent,
            label=f"{agent}@{mode}",
            worlds=worlds,
            seeds=seeds,
            caps=[cap],
            views=[view],
            feedback=feedback,
            sampled=sampled,
            create=presenter(make, mode, messages),
        )
        receipts[mode] = digest(messages)
    summary = audit(records)
    ensure(
        all(summary["rows"][mode]["presentation_sha256"] == h for mode, h in receipts.items()),
        "presented observation or action differs from replay",
    )
    return summary, records


def save(directory, summary, records):
    directory.mkdir(parents=True, exist_ok=False)
    for mode in MODES:
        write_new(directory / f"{mode}.json", records[mode])
    write_new(directory / "summary.json", summary)


def verify(directory):
    records = {mode: read_json(directory / f"{mode}.json") for mode in MODES}
    expected = read_json(directory / "summary.json")
    summary = audit(records)
    ensure(digest(summary) == digest(expected), "presentation audit differs")
    return summary


def study():
    return {
        "protocol": PROTOCOL,
        "repeat_control": repeats.example()[0],
        "controls": {
            name: run(name, worlds=list(WORLDS), seeds=list(SEEDS))[0] for name in CONTROLS
        },
    }
