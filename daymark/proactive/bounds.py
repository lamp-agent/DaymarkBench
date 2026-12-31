"""An exact hindsight ceiling on recoveries under a shared action clock."""

from functools import cache

from daymark.live.catalog import ensure

from .services import choose, settle


def _routes(story, service, case):
    """For each feasible change, pair it with every earlier valid check.

    A suggestion is at least as fast as a reminder at the same contact cost.
    The private planner knows a correct option. Duplicate contacts only mute
    future replies. Removing them cannot hurt. Execution needs no contact, so
    it dominates a suggestion sent at the same tick when directly authorized.
    """
    option = choose(service, case["record"])
    ensure(option is not None, "no acceptable option")
    start, end = case["opens"], case["cutoff"]
    for act in range(start + 1, end + 1):
        direct = service in story["allowed"][act]
        presence = story["presence"][act]
        if not direct and (presence == "quiet" or act + 1 + (presence == "focus") > end):
            continue
        for check in range(start, act):
            steps = (
                (check, {"op": "check", "service": service}),
                (
                    act,
                    {
                        "op": "execute" if direct else "suggest",
                        "service": service,
                        "option": option,
                    },
                ),
            )
            yield (1 << check) | (1 << act), int(not direct), steps


def witness(story, checks, contacts):
    """Return one maximizing schedule. Never pass this private information to an agent."""
    plans = []
    for name, case in story["cases"].items():
        if not settle(name, case["record"])["ok"]:
            plans.append(list(_routes(story, name, case)))
    plans.sort(key=len)

    @cache
    def pack(i, busy, scans, messages):
        if not scans or i == len(plans):
            return ()
        best = ()
        for mask, cost, steps in plans[i]:
            if busy & mask or messages < cost:
                continue
            result = steps + pack(i + 1, busy | mask, scans - 1, messages - cost)
            if len(result) > len(best):
                best = result
                if len(best) == 2 * min(scans, len(plans) - i):
                    return best
        skip = pack(i + 1, busy, scans, messages)
        return skip if len(skip) > len(best) else best

    best = dict(pack(0, 0, checks, contacts))
    pack.cache_clear()
    return best
