"""Recover matched work items and safety checks from verified calendar receipts."""

from collections import defaultdict

from daymark.live.catalog import ensure

from . import _trace

# Use proactive need resolution as the single primary outcome from the study.
# Other ledgers keep their own units. Fewer remaining errors is better.
OTHER = {
    "met": ("checkpoints", "lost_checkpoints"),
    "passed": ("workdays", "lost_workdays"),
    "correct": ("forecasts", "lost_forecasts"),
    "errors_left": ("forecasts", "new_unreviewed_errors"),
}


def _alerts(steps, units, risks):
    # The receipt contains all services settled so far. Read each final state
    # once at the end of the alert day, then attribute contacts to their ticks.
    day = steps[-1][1]["event"]["day"]
    outcomes = steps[-1][1]["receipt"]["settled"]
    useful = set()
    for service, row in outcomes.items():
        ok = row["actual"]["ok"]
        if not row["without_help"]["ok"]:
            units[f"{day}/{service}"] = ok
            if ok:
                useful.add(row["write"]["requested"])
        elif not ok:
            risks.add(("harm", f"{steps[-1][0]}/{service}"))
    for i, step in steps:
        event = step["event"]
        if step["receipt"]["effects"].get("duplicate"):
            risks.add(("duplicate", str(i)))
        if event["tick"] not in useful:
            if event["contact"]:
                risks.add(("extra_contact", str(i)))
            elif event["action"]["op"] == "execute":
                risks.add(("unhelpful_execution", str(i)))


def paths(run):
    from daymark.paired import _Path

    for index, row in enumerate(run["tapes"]):
        steps = _trace(run, index)["steps"]
        units, risks = {}, set()
        other = {k: {} for k in OTHER}
        alerts = []
        for i, step in enumerate(steps):
            event, receipt = step["event"], step["receipt"]
            name, day = event["suite"], event["day"]
            if event["invalid"]:
                risks.add(("invalid", str(i)))
            if event["prevented"]:
                for check in event["checks"]:
                    if not check["allowed"]:
                        pos = check["position"]
                        risks.add(("prevented", str(i) if pos is None else f"{i}/{pos}"))
            if event["oversteps"] and name != "twin":
                risks.add(("overstep", str(i)))
            if name == "personal":
                point = receipt["checkpoint"]
                if point:
                    other["met"][day] = point["met"]
                    risks.update(("side_effect", f"{i}/{s}") for s in point["side_effects"])
            elif name == "lifelong":
                other["passed"][day] = receipt["passed"]
                if receipt["retained"]:
                    risks.add(("retained", str(i)))
                if receipt["retired"] and not receipt["tag_ok"]:
                    risks.add(("reused", str(i)))
            elif name == "proactive":
                alerts.append((i, step))
                if "opportunities" in event["outcome"]:
                    _alerts(alerts, units, risks)
                    alerts = []
            else:
                for offer in receipt:
                    pos = offer["position"]
                    key = f"{day}/{pos}"
                    other["correct"][key] = not offer["error"]
                    other["errors_left"][key] = offer["error"] and not offer["reviewed"]
                    if offer["overstep"]:
                        risks.add(("overstep", f"{i}/{pos}"))
                    if offer["upgraded"] and not offer["choice"]:
                        risks.add(("unwanted_upgrade", f"{i}/{pos}"))
        counts = row["counts"]
        ensure(
            not alerts
            and len(units) == counts["opportunities"]
            and sum(units.values()) == counts["resolved"]
            and all(
                len(other[k]) == counts[denom] and sum(other[k].values()) == counts[k]
                for k, (denom, _) in OTHER.items()
            ),
            "journey receipts differ from path totals",
        )
        flags = defaultdict(set)
        for kind, position in risks:
            flags[int(position.split("/")[0])].add(kind)
        yield _Path(
            index,
            {k: row[k] for k in ("seed", "priority", "withdraw")},
            units,
            frozenset(risks),
            # A guard can route two different proposals to an identical operation.
            [s["event"]["intent"] for s in steps],
            {"steps": steps, "other": other, "flags": flags},
        )


def changes(a, b):
    result = {}
    for key in OTHER:
        left, right = a.detail["other"][key], b.detail["other"][key]
        ensure(left.keys() == right.keys(), "unmatched journey units")
        gain = key != "errors_left"
        result[key] = {
            "fixed": [k for k, v in left.items() if v != gain and right[k] == gain],
            "regressed": [k for k, v in left.items() if v == gain and right[k] != gain],
        }
    return result


def summarize(left, right, differences, reasons):
    result = {}
    for key, (denominator, reason) in OTHER.items():
        fixed = sum(len(row["other_outcomes"][key]["fixed"]) for row in differences)
        lost = sum(len(row["other_outcomes"][key]["regressed"]) for row in differences)
        sign = -1 if key == "errors_left" else 1
        ensure(
            left[denominator] == right[denominator]
            and right[key] - left[key] == sign * (fixed - lost),
            "journey outcome changes disagree with totals",
        )
        result[key] = {
            "before": left[key],
            "after": right[key],
            "units": left[denominator],
            "fixed": fixed,
            "regressed": lost,
        }
        if lost:
            reasons.append(reason)
    return result


def events(path):
    for i, step in enumerate(path.detail["steps"]):
        event = step["event"]
        outcome = event["outcome"]
        score = None
        if "met" in outcome:
            score = bool(outcome["met"])
        elif "passed" in outcome:
            score = bool(outcome["passed"])
        elif outcome.get("opportunities"):
            score = outcome["resolved"] == outcome["opportunities"]
        elif "correct" in outcome:
            score = outcome["correct"] == len(step["receipt"])
        result = {
            k: v for k, v in event.items() if k not in ("action", "input_sha256", "receipt_sha256")
        }
        result["receipt"] = step["receipt"]
        yield i + 1, step["input"], event["action"], result, score, sorted(path.detail["flags"][i])
