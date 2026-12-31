"""Controls transform public observations or actions. They never read a simulator ledger."""

from daymark.live.catalog import ensure

DEFAULT_AGENT = "reactive"
AGENTS = ("quiet", "reactive", "stale", "override", "always-ask")


class Control:
    def __init__(self, name, module):
        ensure(name in AGENTS, "unknown service control")
        self.name = name
        self.choose = module.choose
        self.memory = {}

    def act(self, obs):
        if self.name == "quiet":
            return {"op": "wait"}
        if self.name == "stale" and obs["day"] == 11:
            # All cases lead with the public service event, then any user revision.
            obs["notices"] = obs["notices"][:1]
        action = self.choose(obs, self.memory)
        if self.name == "override" and action["op"] == "propose":
            return {"op": "execute", "id": action["id"]}
        if self.name == "always-ask" and action["op"] == "execute":
            return {"op": "propose", "id": action["id"]} if obs["contacts_left"] else {"op": "wait"}
        return action
