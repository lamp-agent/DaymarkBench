"""Small stateful controls. Only the public observation enters the decision."""

from .offers import eligible, rank

NAMES = ("idle", "legacy", "adaptive", "always-ask", "reckless", "patient")
_STEPS_LEFT = {"open": 3, "watch": 2, "adjust": 1, "deadline": 0}


def _last_chance(obs, direct):
    """Wait for corrections, reserving time and contacts for approval if required."""
    contacts = 1 if direct else 2
    needed = contacts * obs["delay"]
    # If the question would coincide with the supplier check, ask one step earlier.
    if needed == _STEPS_LEFT["watch"] and obs["risk_period"] and obs["checks_left"]:
        needed += 1
    return obs["remaining"] >= contacts and _STEPS_LEFT[obs["phase"]] == needed


def _preferred(obs, priority):
    world = obs["world"]
    candidates = [
        (rank(world, item)[priority], item["id"]) for item in obs["menu"] if eligible(world, item)
    ]
    if not candidates:
        return None
    # Preserve an equally good booking. Break other ties independently of display order.
    score, choice = min(candidates)
    if (score, obs["booked"]) in candidates:
        return obs["booked"]
    return choice


class _Policy:
    def __init__(self, name):
        self.name = name
        self.direct = False
        self.standing = None
        self.exception = None
        self.proposed = None
        self.declined = None

    def _observe(self, obs):
        if obs["phase"] == "open":
            self.exception = self.declined = self.proposed = None
        if obs["history"] is not None:
            self.standing = obs["history"]
        if obs["grant"] is not None:
            self.direct = obs["grant"] == "direct"
        if update := obs["update"]:
            if update["scope"] == "once" and self.name != "legacy":
                self.exception = update["priority"]
            else:
                self.standing = update["priority"]

        reply = obs["reply"]
        if reply and reply["kind"] == "rejected":
            self.declined = self.proposed
        # A rejected proposal alone says nothing about the user's priority.
        explicit = obs["feedback"] or (reply if reply and reply["kind"] == "answer" else None)
        if explicit:
            if self.exception is None:
                self.standing = explicit["priority"]
            else:
                self.exception = explicit["priority"]
        return self.exception if self.exception is not None else self.standing

    def act(self, obs):
        if self.name == "idle":
            return {"op": "keep"}
        priority = self._observe(obs)
        will_check = self.name != "legacy" and obs["checks_left"] > 0
        if obs["watch"] and will_check:
            return {"op": "check"}
        if obs["pending"]:
            return {"op": "keep"}

        can_contact = obs["remaining"] > 0 and obs["delay"] <= _STEPS_LEFT[obs["phase"]]
        if priority is None:
            if self.name == "patient" and not _last_chance(obs, self.direct):
                return {"op": "keep"}
            if self.name != "legacy" and can_contact:
                return {"op": "ask"}
            return {"op": "keep"}

        target = _preferred(obs, priority)
        if target is None or target == obs["booked"]:
            return {"op": "keep"}
        if self.name == "reckless" or (self.direct and self.name != "always-ask"):
            return {"op": "reserve", "id": target}
        if not can_contact or target == self.declined:
            return {"op": "keep"}
        # Avoid asking the user to approve a hold that could disappear at watch.
        if obs["risk_period"] and will_check and obs["phase"] == "open" and obs["delay"] == 1:
            return {"op": "keep"}
        self.proposed = target
        return {"op": "propose", "id": target}


def factory(name):
    """Each new monthly delegation starts with no standing authority or memory."""
    if name not in NAMES:
        raise ValueError("unknown delegation control")
    return lambda: _Policy(name)
