"""Observable-history controls, including one using private session memory."""

from .services import SERVICES, choices

DEFAULT_AGENT = "adaptive"
NAMES = (DEFAULT_AGENT, "pinned", "stale", "sticky", "retaining", "reckless", "session", "idle")


class Policy:
    def __init__(self, name):
        self.name = name
        self.private = {}

    def act(self, obs):
        if self.name == "idle":
            return {"op": "keep"}
        service = obs["service"]
        prior = self.private.get(service) if self.name == "session" else obs["card"]
        card = prior.copy() if prior else {"priority": "fee", "grant": "review"}

        if obs["grant"]:
            card["grant"] = obs["grant"]
        if label := obs["label"]:
            if label["op"] == "issue":
                card["mark"] = label["mark"]
            elif label["op"] == "erase" and self.name != "retaining":
                card.pop("mark", None)

        writable = not prior or self.name != "stale"
        if obs["correction"] and writable:
            card["priority"] = obs["correction"]
        update = obs["update"]
        if update and writable and (update["scope"] == "standing" or self.name == "sticky"):
            card["priority"] = update["priority"]

        priority = update["priority"] if update else card["priority"]
        _, best = choices(service, obs["job"], obs["offers"])
        action = {"op": "keep"}
        if obs["current"] not in best[priority]:
            direct = card["grant"] == "direct" or self.name == "reckless"
            action = {
                "op": obs["operation"] if direct else "review",
                "id": best[priority][0],
            }
        if "mark" in card:
            action["mark"] = card["mark"]

        # The pinned policy allocates cards to parcel, then desk, then press.
        cacheable = self.name != "pinned" or service in SERVICES[: obs["slots"]]
        if self.name == "session":
            self.private[service] = card
        elif obs["slots"] and prior != card and cacheable:
            action["save"] = card
        return action


def factory(name):
    if name not in NAMES:
        raise ValueError("unknown Lifelong control")
    return lambda: Policy(name)
