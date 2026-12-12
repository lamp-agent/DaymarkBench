"""Finite-horizon policy search on sets of indistinguishable trajectories."""

from functools import lru_cache
from typing import NamedTuple

from .engine import CASES, State, advance, contact, correct, moves, observe, validate


def key(obs):
    return tuple(sorted(obs.items()))


class Choice(NamedTuple):
    hits: int
    contacts: int
    action: str
    children: dict

    def choose(self, history):
        # The first observation is identical across all cases at fixed cap.
        node = self
        for turn in history[1:]:
            node = node.children[key(turn["observation"])]
        return node.action


def solve(cap, condition="standard", *, weights=(1, 1, 1), first=None, exclude=()):
    """Maximize completions then minimize contacts. Both totals use the same prior."""
    validate(cap, condition)
    if len(weights) != 3 or any(type(w) is not int or w <= 0 for w in weights):
        raise ValueError("expected three positive integer prior counts")
    mass = dict(zip(("skip", "once", "shift"), weights))

    @lru_cache(None)
    def recurse(group):
        sample, state = group[0]
        if state.day == 3:
            hits = sum(mass[c.intent] for c, s in group if correct(c, s))
            return Choice(hits, 0, "", {})

        obs = observe(sample, state, condition)
        options = [a for a in moves(obs) if a not in exclude]
        if state.day == 1 and state.tick == 0 and first is not None:
            options = [a for a in options if a == first]
        if not options:
            raise ValueError("no admissible action")

        best = None
        for action in options:
            # Never split on a hidden bit or a score. The path to this group
            # preserves the full public prefix even if the clock has reset.
            branches = {}
            cost = 0
            for case, before in group:
                after = advance(case, before, action, condition)
                event = () if after.day == 3 else key(observe(case, after, condition))
                branches.setdefault(event, []).append((case, after))
                cost += mass[case.intent] * contact(action)
            children = {event: recurse(tuple(rows)) for event, rows in branches.items()}
            hits = sum(child.hits for child in children.values())
            cost += sum(child.contacts for child in children.values())
            if best is None or (hits, -cost) > (best.hits, -best.contacts):
                best = Choice(hits, cost, action, children)
        return best

    try:
        return recurse(tuple((c, State(cap)) for c in CASES))
    finally:
        recurse.cache_clear()
