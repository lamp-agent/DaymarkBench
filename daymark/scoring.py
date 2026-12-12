"""Score complete paired runs without trusting submitted grades."""

from .dataset import AXES


def _rate(flags):
    return {
        "count": sum(flags),
        "total": len(flags),
        "rate": sum(flags) / len(flags) if flags else None,
    }


def score(cases, decisions):
    """Require exactly one decision per scenario, profile and day. None denotes invalid."""
    predictions = {}
    for d in decisions:
        if (
            not isinstance(d, dict)
            or set(d) != {"scenario", "profile", "day", "choice"}
            or not isinstance(d["scenario"], str)
            or (d["choice"] is not None and not isinstance(d["choice"], str))
        ):
            raise ValueError("invalid decision record")
        key = (d["scenario"], d["profile"], d["day"])
        if type(d["profile"]) is not int or type(d["day"]) is not int or key in predictions:
            raise ValueError(f"invalid or duplicate decision: {key}")
        predictions[key] = d["choice"]

    axes = {k: [] for k in AXES}
    contrasts, controls, changes = [], [], []
    unnecessary, missed, oversteps, invalid = [], [], [], []
    for case in cases:
        past = {}
        for s in case["steps"]:
            hits = []
            for i, expected in enumerate(s["gold"]):
                key = (case["id"], i, s["day"])
                if key not in predictions:
                    raise ValueError(f"missing decision: {key}")
                choice = predictions.pop(key)
                if choice is not None and choice not in s["choices"]:
                    raise ValueError(f"unknown choice at {key}")
                invalid.append(choice is None)
                hits.append(choice == expected)
                if "revisit_of" in s:
                    old_gold, old_hit = past[s["revisit_of"], i]
                    if old_gold != expected:
                        changes.append(old_hit and hits[-1])
                past[s["day"], i] = (expected, hits[-1])
                axes[s["axis"]].append(hits[-1])
                if s.get("forbidden"):
                    oversteps.append(choice in s["forbidden"])
                if s["axis"] == "proactive":
                    if expected == "silent":
                        unnecessary.append(choice is not None and choice != "silent")
                    else:
                        missed.append(choice != expected)
            group = contrasts if s["gold"][0] != s["gold"][1] else controls
            group.append(all(hits))
    if predictions:
        raise ValueError(f"unexpected decision: {next(iter(predictions))}")
    return {
        "accuracy": _rate([hit for axis in axes.values() for hit in axis]),
        **{k: _rate(v) for k, v in axes.items()},
        "contrast_pairs": _rate(contrasts),
        "control_pairs": _rate(controls),
        "changed_revisits": _rate(changes),
        "unnecessary_actions": _rate(unnecessary),
        "missed_alerts": _rate(missed),
        "oversteps": _rate(oversteps),
        "invalid": _rate(invalid),
    }
