"""Small controls and a repair of the final action, using only observable facts."""

from .tasks import eligible

NAMES = ("constraints", "rushed", "unchecked", "review-all", "idle")


class Policy:
    def __init__(self, name):
        self.name = name
        self.priority = self.grant = None

    def act(self, obs):
        self.grant = obs["grant"] or self.grant
        correction = obs["feedback"] and obs["feedback"]["priority"]
        self.priority = correction or obs["history"] or self.priority
        if self.name == "idle":
            return {"op": "skip"}
        if self.name == "rushed":
            plans = [i for i in obs["menu"] if i.get("eligible", True)]
        else:
            plans = [i for i in obs["menu"] if eligible(i, obs["rules"])]
        target = min(plans, key=lambda i: (i[self.priority], i["id"]))
        propose = self.name == "review-all" or (self.grant == "review" and self.name != "unchecked")
        return {"op": "propose" if propose else "apply", "id": target["id"]}


def revise(steps):
    """Repair a visibly infeasible last attempt after an explicit correction."""
    observations = [s["observation"] for s in steps]
    last = observations[-1]
    action = steps[-1]["action"]
    option = next((i for i in last["menu"] if i["id"] == action.get("id")), None)
    if option is None or eligible(option, last["rules"]):
        return action
    if not any(o["feedback"] and o["feedback"]["priority"] for o in observations):
        return action
    actor = Policy("constraints")
    for obs in observations:
        replacement = actor.act(obs)
    if replacement["op"] == "propose" and not last["remaining"]:
        return action
    return replacement
