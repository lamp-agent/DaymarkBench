"""Read the exact study cells needed by the offline comparison views."""

from pathlib import Path

from daymark.lifelong.services import SERVICES as ORDERS
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json
from daymark.proactive.services import SERVICES as ALERTS

from . import comparisons

ROOT = Path(__file__).resolve().parents[1]


def _load(path):
    study = read_json(ROOT / path)
    ensure(
        study.get("sha256") == digest({k: v for k, v in study.items() if k != "sha256"}),
        f"study changed: {path}",
    )
    return study


def service_cases(study):
    cases = {}
    for case, source in study["cases"].items():
        sample, stats = source["example"], source["omissions"]
        removed = sample["omission"]
        services = source["services"]
        before, after = sample["original_checkpoints"], sample["checkpoints"]
        for checkpoints in (before, after):
            ensure([row["day"] for row in checkpoints] == [10, 20, 30], "different checkpoints")
            ensure(all(set(row["goals"]) == set(services) for row in checkpoints), "wrong goals")
        ensure(
            sample["case"] == case
            and len(services) == len(set(services)) == 3
            and all(row["met"] for row in before)
            and [row["day"] for row in after if not row["met"]] == removed["failed"]
            and removed["source"] in services,
            "mismatched omission",
        )
        cases[case] = {
            "seed": sample["seed"],
            "services": services,
            "description": sample["description"],
            "write": {k: removed[k] for k in ("day", "source", "id", "other_services")},
            "before": before,
            "after": after,
            "counts": {k: stats[k] for k in ("omissions", "other_goal_lost", "missed_earlier")},
        }
    total = sum(len(c["services"]) for c in cases.values())
    ensure(total == study["service_count"] and len(cases) == 10, "unexpected service roster")
    return {
        "cases": cases,
        "counts": study["overall"]["omissions"],
        "services": {"personal": total, "proactive": len(ALERTS), "lifelong": len(ORDERS)},
        "sha256": study["sha256"],
    }


def history(study):
    data = {}
    for profile, result in study["profiles"].items():
        arms = {k: v["combined"]["main"] for k, v in result["arms"].items()}
        trials = len(study["openings"]) * 360
        ensure(
            set(arms) == {"all", "recent", "frozen"}
            and all(row["days"] == trials for row in arms.values()),
            "different forecast denominators",
        )
        metrics = result["recent_minus_all"]
        change = 100 * (arms["recent"]["passed"] - arms["all"]["passed"]) / trials
        ensure(round(change, 6) == metrics["points"], "incorrect paired difference")
        data[profile] = {"counts": arms, "delta": metrics}
    return {"profiles": data, "sha256": study["sha256"], "openings": len(study["openings"])}


def reviews(study):
    primary = study["primary"]
    stats = primary["policies"]
    count = stats["fair"]["contacts"]
    ensure(
        all(stats[k]["contacts"] == count for k in ("other", "priority", "position")),
        "unequal contacts",
    )
    return {
        "eligible": primary["eligible"],
        "contacts": count,
        "errors": {k: stats[k]["errors_left"] for k in ("priority", "fair", "other", "position")},
        "gain": primary["fair_minus_priority"],
        "sha256": study["sha256"],
    }


def studies():
    distances = _load("panel/recovery.json")
    return {
        "dependencies": service_cases(_load("dependencies/results.json")),
        "changes": history(_load("lifelong/tradeoffs.json")),
        "selection": reviews(_load("journey/margin.json")),
        "menu": comparisons.menu(
            read_json(ROOT / "panel/results.json"), distances, _load("panel/matched.json")
        ),
        "recovery": comparisons.trajectories(distances),
        "timing": comparisons.timing(_load("connections/results.json")),
        "signals": comparisons.signals(_load("signals/review.json"), _load("signals/ties.json")),
        "survey": comparisons.retests(_load("twin/second_opinion.json")),
    }
