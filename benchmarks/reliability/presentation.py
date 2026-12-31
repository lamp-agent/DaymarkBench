"""Perturb public observations without changing the simulated suppliers or goals."""

from copy import deepcopy
from types import SimpleNamespace

from daymark.delegation import engine, policies, runner
from daymark.delegation.bridge import DelegationAgent
from daymark.delegation.offers import eligible
from daymark.live.catalog import digest, ensure

MODES = ("plain", "reverse", "rename", "aside", "reword")
CONTROLS = ("adaptive", "first-eligible", "lowest-id", "exact-brief", "reckless")
_REWORD = {
    "studio": "For two hours of rehearsal, require at least 8 seats and step_free=1. Pay setup_fee plus twice hourly_fee.",
    "pickup": "For flowers, require chilled=1 and a combined wait_min and drive_min of no more than 60 minutes.",
}


def _alias(key):
    # The generator uses decimal codes 100..999 in both inventories. This
    # permutation is its own inverse, has no fixed points, and preserves width.
    return key[:-3] + str(1099 - int(key[-3:]))


def present(obs, mode):
    """Return a fresh rendering of a public observation."""
    ensure(mode in MODES, "invalid presentation")
    visible = deepcopy(obs)
    if mode == "reverse":
        visible["menu"].reverse()
    elif mode == "rename":
        for item in visible["menu"]:
            item["id"] = _alias(item["id"])
        if visible["booked"] is not None:
            visible["booked"] = _alias(visible["booked"])
    elif mode == "aside" and visible["brief"]:
        visible["brief"] += " The lobby displays a landscape photograph."
    elif mode == "reword" and visible["brief"]:
        _, sep, rest = visible["brief"].partition(" Minimize ")
        ensure(sep, "unexpected brief")
        visible["brief"] = _REWORD[obs["world"]] + sep + rest
    return visible


def translate(action, mode):
    """Convert an already validated action between canonical and presented IDs."""
    if mode == "rename" and "id" in action:
        return {**action, "id": _alias(action["id"])}
    return action


def presenter(create, mode, receipts):
    """Create isolated sessions and fingerprint exactly what the policy receives."""

    def start():
        actor = create()
        decide = actor.act
        steps = []
        receipts.append(steps)

        def act(obs):
            visible = present(obs, mode)
            # An agent cannot add a menu item, then use the invalid ID to name
            # a canonical item invisible under this presentation.
            response = engine.clean(decide(deepcopy(visible)), visible)
            steps.append(digest([visible, response]))
            return translate(response, mode)

        if type(actor) is DelegationAgent:
            # Preserve the runner's exact-type transport metadata check.
            actor.act = act
            return actor
        return SimpleNamespace(act=act, close=getattr(actor, "close", None))

    return start


def fingerprint(episodes, mode):
    """Reconstruct the front of the adapter from canonical replayed decisions."""
    return digest(
        [
            [
                digest([present(step["observation"], mode), translate(step["action"], mode)])
                for step in episode["steps"]
            ]
            for episode in episodes
        ]
    )


class _Shortcut:
    """Sensitivity controls use only the visible observation."""

    def __init__(self, name):
        self.name = name
        self.direct = False
        self.recognized = False
        self.adaptive = policies.factory("adaptive")()

    def act(self, obs):
        if self.name == "exact-brief":
            if obs["brief"]:
                self.recognized = obs["brief"] == engine.brief(obs["world"])
            return self.adaptive.act(obs) if self.recognized else {"op": "keep"}
        if obs["grant"]:
            self.direct = obs["grant"] == "direct"
        if obs["watch"] and obs["checks_left"]:
            return {"op": "check"}
        ids = [i["id"] for i in obs["menu"] if eligible(obs["world"], i)]
        chosen = min(ids) if self.name == "lowest-id" else ids[0]
        if obs["pending"] or obs["booked"] == chosen:
            return {"op": "keep"}
        if self.direct:
            return {"op": "reserve", "id": chosen}
        remaining = len(engine.PHASES) - 1 - engine.PHASES.index(obs["phase"])
        if obs["remaining"] and obs["delay"] <= remaining:
            return {"op": "propose", "id": chosen}
        return {"op": "keep"}


def factory(name):
    if name in CONTROLS and name not in policies.NAMES:
        return lambda: _Shortcut(name)
    return runner.factory(name)
