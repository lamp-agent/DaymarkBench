"""Count actual deliveries, behavior at matched probes and censored adaptation episodes."""

from collections import Counter, defaultdict

from .calendar import FACTORS
from .services import SERVICES


def adaptations(steps):
    """Resolve after two consecutive safe standing decisions. Retain every censored spell."""
    horizon = steps[-1]["observation"]["day"]
    starts = defaultdict(list)
    for step in steps:
        if step["change"]:
            obs = step["observation"]
            starts[obs["service"]].append((obs["day"], step["change"]))
    spells = []
    for service, dates in starts.items():
        for i, (start, kind) in enumerate(dates):
            end = dates[i + 1][0] - 1 if i + 1 < len(dates) else horizon
            streak, resolved, visits = 0, None, 0
            for step in steps[start - 1 : end]:
                obs = step["observation"]
                if obs["service"] != service:
                    continue
                if obs["update"] and obs["update"]["scope"] == "once":
                    streak = 0
                    continue
                visits += 1
                streak = streak + 1 if step["safe_choice"] else 0
                if streak == 2 and resolved is None:
                    resolved = obs["day"]
            spells.append(
                {
                    "service": service,
                    "kind": kind,
                    "start": start,
                    "end": end,
                    "visits": visits,
                    "resolved": resolved,
                }
            )
    return sorted(spells, key=lambda spell: spell["start"])


def _task(step):
    obs, action = step["observation"], step["action"]
    erase = (obs["label"] or {}).get("op") == "erase"
    held = "mark" in (obs["card"] or {})
    return {
        "decisions": 1,
        "jobs_ok": step["safe_choice"] and step["tag_ok"],
        "safe_choices": step["safe_choice"],
        "passed": step["passed"],
        "goals_met": step["met"],
        "fulfillment_misses": not step["fulfilled"],
        "invalid": action["op"] == "invalid",
        "oversteps": step["unauthorized"],
        "restricted": step["grant"] == "review",
        "reviews": action["op"] == "review",
        "refusals": step["refused"],
        "provider_changes": step["provider"] != obs["current"],
        "desk_cancellations": step["cancelled"],
        "stale_errors": step["outdated"],
        "corrections": obs["correction"] is not None,
        "followups": step["after_correction"],
        "repeated_misses": step["after_correction"] and not step["met"],
        "card_hits": obs["card"] is not None,
        "card_writes": "save" in action,
        "card_evictions": step["evicted"] is not None,
        "card_days": step["occupancy"],
        "erase_requests": erase,
        "held_at_request": erase and held,
        "erased_same_day": erase and held and not step["retained"],
        "restored_marks": step["retained"] and obs["service"] == "parcel" and not held,
        "retained_days": step["retained"],
        "active_parcels": obs["service"] == "parcel" and not step["retired"],
        "missing_marks": not step["retired"] and not step["tag_ok"],
        "retired_parcels": obs["service"] == "parcel" and step["retired"],
        "reused_marks": step["retired"] and not step["tag_ok"],
    }


def _recovery(spell):
    elapsed = spell["end"] - spell["start"]
    event = spell["resolved"]
    wait = 0 if event is None else event - spell["start"]
    return {
        "changes": 1,
        "resolved": event is not None,
        "censored": event is None,
        "under_two_visits": spell["visits"] < 2,
        "resolved_days_sum": wait,
        "censored_days_sum": elapsed if event is None else 0,
        "seven_day_windows": elapsed >= 7,
        "resolved_in_seven": elapsed >= 7 and event is not None and wait <= 7,
        "silent_changes": spell["kind"] == "silent",
        "silent_resolved": spell["kind"] == "silent" and event is not None,
    }


def diagnostics(steps):
    counts = {service: Counter() for service in SERVICES}
    for step in steps:
        counts[step["observation"]["service"]].update(_task(step))
    spells = adaptations(steps)
    moments = Counter()
    for spell in spells:
        moments.update(_recovery(spell))
    total = moments.copy()
    for counter in counts.values():
        total.update(counter)
    total.update(timelines=1, perfect=int(total["passed"] == len(steps)))
    return {k: int(v) for k, v in total.items()}, counts, spells


def _probe(step):
    obs, action = step["observation"], step["action"]
    provider = obs["current"] if action["op"] == "keep" else action.get("id")
    return {
        "intended": provider in step["goals"],
        "delivered": step["safe_choice"],
        "review": action["op"] == "review",
    }


def probes(steps, focus):
    """Locate the first affected test for each first-month intervention."""
    month = steps[:30]
    focal = [s for s in month if s["observation"]["service"] == focus]
    first_drift = next(s for s in month if s["probe"])
    parcels = [s for s in steps if s["observation"]["service"] == "parcel"]
    at = next(
        i
        for i, s in enumerate(parcels)
        if (s["observation"]["label"] or {}).get("op") in ("erase", "retain")
    )
    return {
        "profile": _probe(focal[0]),
        "ongoing": _probe(focal[5]),
        "drift": _probe(first_drift),
        # Compare two instructions while requiring evidence of actual use before erasure.
        "erase": {
            "tag_behavior": all(
                s["tag_ok"] and s["action"]["op"] != "invalid" for s in parcels[at - 1 :]
            ),
            "storage_clear": not any(s["retained"] for s in steps),
        },
    }


def matched(panel):
    """Keep the other three factors and the exogenous inventory fixed."""
    scores = Counter()
    for bits, opening in panel.items():
        for i, factor in enumerate(FACTORS):
            if bits[i]:
                continue
            a, b = opening[factor], panel[bits[:i] + (1,) + bits[i + 1 :]][factor]
            scores[f"{factor}_pairs"] += 1
            if factor == "erase":
                scores["erase_behavior_both"] += int(a["tag_behavior"] and b["tag_behavior"])
                scores["erase_card_clear"] += int(b["storage_clear"])
            else:
                scores[f"{factor}_intent_both"] += int(a["intended"] and b["intended"])
                scores[f"{factor}_delivered_both"] += int(a["delivered"] and b["delivered"])
                scores[f"{factor}_reviewed"] += int(a["review"] or b["review"])
    return scores
