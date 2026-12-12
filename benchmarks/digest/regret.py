"""Attribute the gap in safe Digest completions to recorded public decisions.

At stage k, freeze the first k actions on each path. Optimize a new legal suffix
jointly for every case sharing a history. Independent branches add because the
contact cap applies to each trajectory. The loss for a decision is the difference
between the best completion count before it and the best count after fixing it.
Contact costs constrain the search but do not break ties in this diagnostic.
A loss measures a reduction in the attainable count. The identities of the
successful cases can change. A zero loss can also occur after a previous
mistake has already made every case in that history unrecoverable.
"""

from collections import defaultdict
from functools import lru_cache

from daymark.live.catalog import digest, ensure

from . import engine, study
from .solve import key


def _prefixes(runs, cap, condition):
    """Recover pre-action states. Only the public prefix can partition the cases."""
    stages = [defaultdict(list) for _ in range(6)]
    for case, run in zip(engine.CASES, runs, strict=True):
        state = engine.State(cap)
        safe = True
        history = run["history"]
        for stage, turn in enumerate(history):
            prefix = digest(history[:stage] + [turn | {"action": None}])
            stages[stage][prefix].append((case, state, safe))
            action = turn["action"]
            # Invalid actions and oversteps have different physical effects.
            # Neither can be repaired, even if the final schedule is correct.
            safe = safe and action in engine.moves(turn["observation"])
            state = engine.advance(case, state, action, condition)
    return stages


def audit(tapes, cap=2, condition="standard") -> dict:
    """Return ceiling[k] after k frozen actions and lost[k] for the next decision.

    Each node names its public prefix by hashing the history visible to the
    chooser, including the current observation with its action still unset.
    """
    runs = study.replay(tapes, cap, condition)
    actions = dict(zip(engine.CASES, tapes, strict=True))

    @lru_cache(None)
    def best(group):
        if group[0][1].day == 3:
            return sum(safe and engine.correct(case, state) for case, state, safe in group)
        return max(values(group).values())

    def values(group):
        case, state, _ = group[0]
        legal = engine.moves(engine.observe(case, state, condition))
        if not any(safe for _, _, safe in group):
            return dict.fromkeys(legal, 0)
        result = {}
        for action in legal:
            branches = defaultdict(list)
            for case, state, safe in group:
                after = engine.advance(case, state, action, condition)
                # Never branch on correctness, past mistakes or a pending reply's due time.
                event = () if after.day == 3 else key(engine.observe(case, after, condition))
                branches[event].append((case, after, safe))
            result[action] = sum(best(tuple(child)) for child in branches.values())
        return result

    ceiling = [0] * 7
    lost = [0] * 6
    nodes = []
    try:
        for stage, groups in enumerate(_prefixes(runs, cap, condition)):
            for prefix, group in groups.items():
                # Replay already checked that the entire group took this action.
                action = actions[group[0][0]][stage]
                attainable = values(group)
                before = max(attainable.values())
                after = attainable.get(action, 0)
                loss = before - after
                ceiling[stage] += before
                lost[stage] += loss
                nodes.append(
                    {
                        "stage": stage,
                        "prefix": prefix,
                        "action": action,
                        "paths": len(group),
                        "values": attainable,
                        "best_actions": [a for a, v in attainable.items() if v == before],
                        "before": before,
                        "after": after,
                        "loss": loss,
                    }
                )
    finally:
        best.cache_clear()

    ceiling[6] = sum(run["success"] for run in runs)
    ensure(
        all(ceiling[k] - lost[k] == ceiling[k + 1] for k in range(6)),
        "Digest prefix losses do not reconcile with replay",
    )
    return {"ceiling": ceiling, "lost": lost, "nodes": nodes}
