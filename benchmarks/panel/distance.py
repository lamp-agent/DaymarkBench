"""Exact action replacement costs in hindsight, for delegation with one contact."""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass
from itertools import chain

from benchmarks.crosscheck import ledger
from daymark.delegation import bounds, engine
from daymark.live.catalog import ensure

from .decisions import choices

DAYS = tuple(chain.from_iterable(engine.DAYS))
SIZE = len(DAYS)
UNTOUCHED = SIZE + 1


def _key(state):
    """What determines future legal actions, targets, changes of holdings and success?"""
    # A visible menu can lag a cancellation. The cached booking, prior conversation
    # and feedback influence a policy, but never legal suffixes given full knowledge.
    waiting = None
    if state.pending:
        due, proposal = state.pending
        waiting = due, proposal["op"], proposal.get("id")
    return (
        state.hold,
        state.remaining,
        state.checks,
        waiting,
        tuple(i["id"] for i in state.visible),
    )


def _edges(story, bits, state, turn):
    profile, scope, withdraw, shock = bits
    block, tick = divmod(turn, 4)
    period = block + 1
    priority = story["request"] if period == 2 or (period > 2 and scope) else profile
    targets = engine.target_ids(story["world"], state.menu, priority)
    state.deliver(tick, priority, targets)
    if shock and period == story["risk"] and tick == 1:
        state.menu = story["backups"]
        state.hold = None
        targets = engine.target_ids(story["world"], state.menu, priority)
    obs = {
        "day": DAYS[turn],
        "phase": engine.PHASES[tick],
        "pending": state.pending is not None,
        "delay": story["delays"][block],
        "menu": state.visible,
    }
    restricted = bool(withdraw and period >= 3)
    for action in choices(obs, "forward").values():
        nxt = copy(state)
        result = nxt.apply(lambda _, candidate=action: candidate, obs, restricted, tick, targets)
        if result["unauthorized"] or result["invalid"]:
            continue
        if result["deadline"] and not result["satisfied"]:
            continue
        yield action, nxt


def _compile(story, bits):
    """Index each legal edge by its operation and ID, independent of the letter shown."""
    alphabet, layers = [], []
    states = [engine._Month(story, cap=1)]
    for turn in range(SIZE):
        neighbors, ids, layer = [], {}, []
        for src, state in enumerate(states):
            for action, nxt in _edges(story, bits, state, turn):
                key = _key(nxt)
                if key not in ids:
                    ids[key] = len(neighbors)
                    neighbors.append(nxt)
                if action not in alphabet:
                    alphabet.append(action)
                layer.append((src, ids[key], alphabet.index(action)))
        if not layer:
            return alphabet, ()
        layers.append(layer)
        states = neighbors
    return alphabet, layers


@dataclass(frozen=True)
class Solution:
    minimum_edits: int | None
    first_locked: int | None
    nearest: tuple[dict, ...]
    latest: tuple[dict, ...]


def _certify(story, bits, actions, edits, first, witness):
    selected = iter(witness)
    played = engine.play(story, bits, 1, "own", lambda _: next(selected))
    other = ledger.replay(story, bits, 1, "own", witness)
    minimum = other.pop("minimum")
    ensure(played == other and minimum <= 1, "hindsight ledgers differ")
    for step in played["steps"]:
        ensure(not step["invalid"] and not step["unauthorized"], "inadmissible replacement")
        ensure(not step["deadline"] or step["satisfied"], "replacement misses a deadline")
    diff = [i for i, (a, b) in enumerate(zip(actions, witness, strict=True), 1) if a != b]
    ensure(len(diff) == edits and next(iter(diff), UNTOUCHED) == first, "different edit count")


class Hindsight:
    """Search the graph twice, minimizing changes and maximizing retained prefix."""

    def __init__(self, story, bits):
        self.story = story
        self.bits = tuple(bits)
        self.required_contacts = bounds.minimum(story, self.bits)
        self.alphabet, self.layers = _compile(story, self.bits)
        ensure((self.required_contacts <= 1) == bool(self.layers), "contact bound differs")

    def _route(self, actions, latest):
        # A legal route reaching the same state can use any of the same future
        # actions. Preserve only the best prefix for the chosen lexicographic order.
        start = (-UNTOUCHED, 0) if latest else (0, -UNTOUCHED)
        current = {0: (*start, b"")}
        for i, (action, layer) in enumerate(zip(actions, self.layers, strict=True), 1):
            match = self.alphabet.index(action) if action in self.alphabet else -1
            out = {}
            for src, dst, symbol in layer:
                a, b, route = current[src]
                edits, first = (b, a) if latest else (a, b)
                if symbol != match:
                    edits += 1
                    first = max(first, -i)
                key = (first, edits) if latest else (edits, first)
                candidate = (*key, route + bytes([symbol]))
                if dst not in out or candidate < out[dst]:
                    out[dst] = candidate
            current = out
        a, b, route = min(current.values())
        edits, first = (b, -a) if latest else (a, -b)
        result = tuple(self.alphabet[i].copy() for i in route)
        _certify(self.story, self.bits, actions, edits, first, result)
        return edits, first, result

    def solve(self, actions):
        ensure(
            type(actions) in (list, tuple)
            and len(actions) == SIZE
            and all(type(a) is dict for a in actions),
            "expected sixteen action dictionaries",
        )
        if not self.layers:
            return Solution(None, 0, (), ())
        edits, first, near = self._route(actions, False)
        other, limit, late = self._route(actions, True)
        ensure(
            other >= edits and first <= limit and (edits == 0) == (limit == UNTOUCHED),
            "inconsistent distances",
        )
        return Solution(edits, limit if edits else None, near, late)
