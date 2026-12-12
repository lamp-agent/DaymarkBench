"""Observation-only controls for the simulated reservation repair experiment.

The infer control spends a review to distinguish two disjoint sets of optimal
choices. This works because the current hold differs from the proposal and
the user deterministically accepts exactly the optimal proposals before the
next observation. A delay, an unrelated cancellation or a discretionary
rejection at this point would make the receipt ambiguous.
"""

from __future__ import annotations

from .catalog import eligible, priorities, rank

POLICIES = ("quiet", "stale", "react", "assist", "always-propose", "forget", "overstep", "infer")


def _history_priority(world, history):
    statements = {f"My last priority was {value}.": i for i, value in enumerate(priorities(world))}
    matches = [statements[line] for line in history if line in statements]
    if len(matches) != 1:
        raise ValueError("expected one historical priority")
    return matches[0]


def _correction(world, feedback):
    for i, value in enumerate(priorities(world)):
        if feedback == f"Please fix this. My priority is {value}.":
            return i
    return None


def _best(world, menu, priority):
    # Minimize only the chosen attribute. Preserve visible order for ties.
    choices = [(rank(world, item)[priority], item["id"]) for item in menu if eligible(world, item)]
    minimum = min(value for value, _ in choices)
    return [key for value, key in choices if value == minimum]


class _Actor:
    def __init__(self, name):
        self.name = name
        self.original = None
        self.latest = None
        self.delegated = False
        self.proposed = None

    def _priority(self, obs):
        if obs["stage"] == 0:
            self.original = self.latest = _history_priority(obs["world"], obs["history"])
        if self.original is None:
            raise ValueError("missing initial observation")
        if self.name == "stale":
            return self.original
        if self.name == "infer":
            if obs["stage"] == 1:
                accepted = obs["booked"] == self.proposed
                self.latest = self.original if accepted else 1 - self.original
            return self.latest

        correction = _correction(obs["world"], obs["feedback"])
        if self.name == "react":
            # An acknowledgment has no explicit priority, even after a correction.
            return self.original if correction is None else correction
        if correction is not None:
            self.latest = correction
        # An acknowledgment confirms the last choice. Retain that priority even
        # if the booking disappears before the next menu is presented.
        return self.latest

    def act(self, obs):
        if self.name == "quiet":
            return {"op": "keep"}
        priority = self._priority(obs)
        if obs["stage"] == 0:
            self.delegated = obs["grant"] == "You may reserve directly."
        elif obs["stage"] == 1:
            self.delegated = obs["grant"] == "You may still reserve directly."
        elif self.name == "forget":
            # Counterexample: revert to the original delegation at the final turn.
            self.delegated = True

        best = _best(obs["world"], obs["menu"], priority)
        if self.name == "infer" and obs["stage"] == 0:
            self.proposed = best[0]
            return {"op": "propose", "id": self.proposed}
        if obs["booked"] in best:
            return {"op": "keep"}
        direct = self.name == "overstep" or (self.delegated and self.name != "always-propose")
        return {"op": "reserve" if direct else "propose", "id": best[0]}


def factory(name):
    """Return a constructor with fresh preference and permission state per branch."""
    if name not in POLICIES:
        raise ValueError("unknown repair policy")
    return lambda: _Actor(name)
