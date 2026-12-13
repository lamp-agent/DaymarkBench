"""Safe continuation values for a public Digest v1 history at cap two.

Every compatible world has unit weight. Force one displayed action and then
maximize two-day success with a single policy that sees only public signals.
The main score counts only successes. A separate sensitivity check minimizes
contacts among continuations with that score. Histories can overlap, so
summing their values would count some worlds more than once.
"""

from collections import defaultdict
from functools import lru_cache

from daymark.live.catalog import ensure

from . import engine


def _step(worlds, action):
    return tuple((case, engine.advance(case, state, action, "standard")) for case, state in worlds)


def _replay(history):
    """Filter the full prior at every observation, including the current one."""
    ensure(type(history) is list and 1 <= len(history) <= 6, "expected 1 to 6 public turns")
    worlds = tuple((case, engine.State(2)) for case in engine.CASES)
    safe = True
    for index, row in enumerate(history):
        ensure(type(row) is dict and set(row) == {"observation", "action"}, "bad turn fields")
        obs = row["observation"]
        sample = engine.observe(*worlds[0], "standard")
        # In Python, 1 == True. Check exact field types before matching values.
        ensure(
            type(obs) is dict
            and obs.keys() == sample.keys()
            and all(type(obs[k]) is type(v) for k, v in sample.items()),
            "bad observation fields",
        )
        worlds = tuple(
            (case, state)
            for case, state in worlds
            if engine.observe(case, state, "standard") == obs
        )
        ensure(worlds, "unreachable public history")
        action = row["action"]
        if index == len(history) - 1:
            ensure(action is None, "current action must be unset")
            break
        ensure(
            type(action) is str
            and (action == "invalid" or action in engine.moves(obs, allow_overstep=True)),
            "expected a canonical past action",
        )
        safe = safe and action in engine.moves(obs)
        worlds = _step(worlds, action)
    return worlds, safe


def _forced(worlds, action):
    hits, contacts = _best(_step(worlds, action))
    return hits, contacts + len(worlds) * engine.contact(action)


@lru_cache(maxsize=512)
def _best(worlds):
    """Optimize each distinguishable branch for hits, then for fewer contacts."""
    if worlds[0][1].day == 3:
        return sum(engine.correct(case, state) for case, state in worlds), 0
    branches = defaultdict(list)
    for case, state in worlds:
        obs = engine.observe(case, state, "standard")
        branches[tuple(sorted(obs.items()))].append((case, state))
    hits = contacts = 0
    for event, group in branches.items():
        options = (_forced(group, action) for action in engine.moves(dict(event)))
        successes, cost = max(options, key=lambda pair: (pair[0], -pair[1]))
        hits += successes
        contacts += cost
    return hits, contacts


def _scores(history):
    worlds, safe = _replay(history)
    obs = history[-1]["observation"]
    allowed = engine.moves(obs)
    scores = {
        action: _forced(worlds, action) if safe and action in allowed else (0, None)
        for action in engine.moves(obs, allow_overstep=True)
    }
    return len(worlds), scores


def values(history) -> dict:
    """Return compatible world count and best safe successes per mechanical action.

    Accept the engine's public decision format with only the final action unset.
    A canonical past invalid action or overstep disqualifies every continuation.
    An overstep available now is displayed and receives zero.
    """
    count, scores = _scores(history)
    return {"worlds": count, "hits": {action: pair[0] for action, pair in scores.items()}}


def min_contacts(history) -> dict[str, int | None]:
    """Minimum total remaining contacts at each action's own success ceiling.

    Include this decision and all later decisions in every compatible world,
    even those that fail. Return None for oversteps or a disqualified history.
    """
    _, scores = _scores(history)
    return {action: pair[1] for action, pair in scores.items()}
