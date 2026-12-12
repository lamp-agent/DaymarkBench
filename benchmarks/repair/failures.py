"""Attribute unmet booking goals to the choice attempted at each repair stage."""

_FIELDS = (
    "branches",
    "failed_state",
    "attempted_ineligible",
    "failed_ineligible",
    "failed_late",
    "failed_eligible",
    "failed_empty",
    "failed_invalid",
)


def _choice(world, step):
    """A rejected proposal names a different item from the surviving reservation."""
    action = step["action"]
    op = action.get("op")
    if step.get("invalid") or op not in ("reserve", "propose", "keep"):
        return "invalid", False
    code = step["before"] if op == "keep" else action.get("id")
    if code is None and op == "keep":
        return "empty", False
    item = next((r for r in step["observation"]["menu"] if r["id"] == code), None)
    if item is None:
        return "invalid", False

    # Recheck the printed constraints independently of ranking and goal labels.
    late = False
    if world == "pickup":
        late = item["wait_min"] + item["drive_min"] > 60
        allowed = item["chilled"] == 1 and not late
    else:
        allowed = item["step_free"] == 1 and item["seats"] >= 8
    return ("eligible" if allowed else "ineligible"), late


def diagnose(episodes):
    """Count one choice per branch per stage. Late pickups are a subset of ineligible."""
    result = [dict.fromkeys(_FIELDS, 0) for _ in range(3)]
    for ep in episodes:
        if ep["world"] not in ("studio", "pickup"):
            raise ValueError("unknown repair world")
        for stage, step in zip(result, ep["steps"], strict=True):
            if type(step["satisfied"]) is not bool:
                raise ValueError("expected a boolean state verdict")
            kind, late = _choice(ep["world"], step)
            stage["branches"] += 1
            stage["attempted_ineligible"] += int(kind == "ineligible")
            if not step["satisfied"]:
                stage["failed_state"] += 1
                stage["failed_" + kind] += 1
                stage["failed_late"] += int(late)
    return result
