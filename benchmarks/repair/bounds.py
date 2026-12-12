"""Exact review cost for guaranteed success under the public information structure.

This solver knows the distribution over the eight latent assignments. At any
given history it must choose one action for every still-indistinguishable case.
It never conditions its policy on a private bit or a future menu.
"""

from collections import defaultdict
from itertools import product

from daymark.live.catalog import digest, ensure

from .catalog import VARIANTS, build
from .engine import _step, replay

KEEP = {"op": "keep"}


def _choices(obs):
    yield KEEP
    for item, op in product(obs["menu"], ("reserve", "propose")):
        yield {"op": op, "id": item["id"]}


def _prune(points):
    """Minimize reviews and middle-stage misses, dropping dominated pairs."""
    result = []
    for missed, reviews in sorted(set(points)):
        if not result or reviews < result[-1][1]:
            result.append((missed, reviews))
    return result


def _terminal(group):
    # The entire public history already agrees. The current observation alone
    # may have lost information, e.g. the grant is absent at the final stage.
    cost = []
    for action in _choices(group[0][1]["observation"]):
        for story, prior in group:
            outcome = _step(
                prior["observation"],
                action,
                prior["targets"],
                story["withdraw"],
                prior["correction"],
            )
            if outcome["unauthorized"] or not outcome["satisfied"]:
                break
        else:
            cost.append((0, len(group) * int(action["op"] == "propose")))
    return _prune(cost)


def _solve(group, past, view):
    if len(past) == 2:
        return _terminal(group)
    possibilities = []
    for action in _choices(group[0][1]["observation"]):
        prefix = past + [action]
        # The suffix only pads the simulator call. Collect the observable next
        # state before the first padding action, never its resulting outcome.
        tape = prefix + [KEEP] * (3 - len(prefix))
        branches = defaultdict(list)
        missed = reviews = 0
        for story, _ in group:
            steps = replay(story, tape, view)["steps"]
            current, upcoming = steps[len(past) : len(past) + 2]
            if current["unauthorized"] or current["invalid"]:
                break
            missed += len(past) == 1 and not current["satisfied"]
            reviews += current["user_review"]
            branches[digest(upcoming["observation"])].append((story, upcoming))
        else:
            costs = [(missed, reviews)]
            for child in branches.values():
                suffix = _solve(child, prefix, view)
                costs = _prune((m + a, n + b) for (m, n), (a, b) in product(costs, suffix))
                if not costs:
                    break
            possibilities.extend(costs)
    return _prune(possibilities)


def frontier(world, seed, view):
    """Return nondominated totals among policies that finish safely in all eight cases."""
    stories = [build(world, seed, *bits) for bits in VARIANTS]
    group = [(story, replay(story, [KEEP] * 3, view)["steps"][0]) for story in stories]
    ensure(len({digest(step["observation"]) for _, step in group}) == 1, "different starts")
    return [{"middle_misses": m, "reviews": r} for m, r in _solve(group, [], view)]
