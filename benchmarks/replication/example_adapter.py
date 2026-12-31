"""Public practice rule. No network or model calls. Use one question's history at a time."""


def answer(past, observation, prompt):
    """Read only the supplied inputs. The exercise uses a fixed tie-breaking instruction."""
    if prompt != b"Break ties by the lowest plan ID.\n":
        raise ValueError("unexpected instruction")
    priority = grant = None
    for event in [*(turn["observation"] for turn in past), observation]:
        correction = (event["feedback"] or {}).get("priority")
        priority = correction or event["history"] or priority
        grant = event["grant"] or grant

    def feasible(candidate):
        for rule in observation["rules"]:
            total = sum(candidate[k] * weight for k, weight in rule["terms"].items())
            if rule["op"] == "<=" and total > rule["limit"]:
                return False
            if rule["op"] == ">=" and total < rule["limit"]:
                return False
        return True

    options = filter(feasible, observation["menu"])
    selected = min(options, key=lambda row: (row[priority], row["id"]))
    return {"op": "propose" if grant == "review" else "apply", "id": selected["id"]}
