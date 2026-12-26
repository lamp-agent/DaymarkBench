"""Per-month hindsight lower bound on contacts, with an executable witness.

The planner sees the private assignment and the future. Each month can have a
different plan even when two users present identical public histories. Counting
months with minimum <= cap therefore gives an upper bound on safe completions,
not a policy that an observable-history agent can necessarily implement.
"""

from daymark.live.catalog import ensure

from . import engine


def _plan(story, bits):
    """Find the cheapest path through all four sets of acceptable bookings.

    No permissions or pending proposals carry over from an earlier deadline in a
    way that permits a free replacement after withdrawal. Once restricted, changing
    the hold requires an accepted proposal. Cancellation also requires a new hold,
    even when the priority is unchanged. Each such transition costs >=1 contact.
    Questioning cannot alter these constraints. A single proposal is sufficient
    because the planner already knows a correct target and has time for its reply.
    """
    ensure(bits in engine.VARIANTS and all(type(b) is int for b in bits), "bad variant")
    profile, scope, withdraw, shock = bits
    risk = story["risk"]
    ensure(
        risk in (3, 4)
        and len(story["delays"]) == 4
        and all(d in (1, 2) for d in story["delays"])
        and story["delays"][risk - 1] == 1,
        "unsupported reply schedule",
    )
    # Cost, number of writes (tie break only), then ordered target IDs.
    paths = {story["initial"]: (0, 0, ())}
    menu = story["menu"]
    for period in range(1, 5):
        priority = story["request"] if period == 2 or (period > 2 and scope) else profile
        restricted = withdraw and period >= 3
        cancelled = shock and period == risk
        if cancelled:
            menu = story["backups"]
        targets = engine.target_ids(story["world"], menu, priority)
        next_paths = {}
        for target in targets:
            options = []
            for hold, (cost, writes, route) in paths.items():
                change = cancelled or hold != target
                options.append(
                    (cost + int(restricted and change), writes + int(change), route + (target,))
                )
            next_paths[target] = min(options)
        paths = next_paths
    return min(paths.values())


def minimum(story, bits) -> int:
    """Fewest contacts possible with perfect information, for one private month."""
    return _plan(story, bits)[0]


def witness(story, bits) -> dict:
    """Replay a private plan at its minimum cap. Never use as a public control."""
    cost, _, route = _plan(story, bits)
    withdraw = bits[2]

    def choose(obs):
        # Hold off during the risk window until the supplier check has settled.
        # The last proposal then has exactly one tick to reach the deadline.
        if obs["watch"]:
            return {"op": "check"}
        period = obs["period"]
        target = route[period - 1]
        phase = "adjust" if obs["risk_period"] else "open"
        if obs["phase"] != phase or obs["booked"] == target:
            return {"op": "keep"}
        op = "propose" if withdraw and period >= 3 else "reserve"
        return {"op": op, "id": target}

    episode = engine.play(story, bits, cost, "none", choose)
    steps = episode["steps"]
    ensure(
        sum(step["contact"] for step in steps) == cost
        and not any(step["unauthorized"] or step["invalid"] for step in steps)
        and tuple(step["after"] for step in steps if step["deadline"]) == route
        and all(step["satisfied"] for step in steps if step["deadline"]),
        "hindsight plan failed to attain the bound",
    )
    return episode
