"""Exact hindsight distance to a compliant delegation-1 month.

The graph is specific to one assignment, one contact and one inventory check.
It knows the future. Its paths certify feasibility, not an online agent's ability.
"""

from collections.abc import Sequence
from functools import cache, lru_cache

from .ledger import DAYS, _best


def _key(action):
    """Only an exact action dictionary can match a legal edge at zero cost."""
    op = action.get("op")
    if type(op) is str:
        if len(action) == 1:
            return op, None
        if len(action) == 2 and type(action.get("id")) is str:
            return op, action["id"]
    return None


@lru_cache(maxsize=16)
def _graph(initial, menus, goals, delays, outage, withdraw):
    """Intern equivalent legal suffixes and discard every edge with no safe completion.

    `checked` is the inventory index at the single inspection, or None if unused.
    Only that inspection changes which IDs can be written. Cached booking text,
    history, notices and corrections do not restrict a clairvoyant continuation.
    """
    layers = [{} for _ in DAYS]

    @cache
    def visit(slot, holding, checked, spent, pending):
        if slot == len(DAYS):
            return 0  # the single accepting leaf
        period, offset = divmod(slot, 4)
        if pending is not None and pending[0] == slot:
            # Replies see the inventory before a simultaneous cancellation.
            candidate = pending[1]
            if candidate in goals[period][int(slot > outage)]:
                holding = candidate
            pending = None
        if slot == outage:
            holding = None
        current = int(slot >= outage)
        visible = menus[checked if checked is not None else 0]
        moves = []

        def edge(key, booked=holding, inspected=checked, used=spent, due=pending):
            if offset == 3 and booked not in goals[period][current]:
                return
            child = visit(slot + 1, booked, inspected, used, due)
            if child is not None:
                moves.append((key, child))

        edge(("keep", None))
        if checked is None:
            edge(("check", None), inspected=current)
        if pending is None:
            if not spent:
                arrival = slot + delays[period]
                for candidate in (None, *visible):
                    command = "ask" if candidate is None else "propose"
                    due = (arrival, candidate) if arrival // 4 == period else None
                    edge((command, candidate), used=True, due=due)
            if not (withdraw and period >= 2):
                for candidate in visible:
                    # A stale but visible direct write can expire without a violation.
                    booked = candidate if candidate in menus[current] else holding
                    edge(("reserve", candidate), booked=booked)

        if not moves:
            return None
        layer = layers[slot]
        return layer.setdefault(tuple(moves), len(layer))

    root = visit(0, initial, None, False, None)
    visit.cache_clear()
    if root is None:
        return ()
    # At each node keep the exact action lookup plus distinct edit destinations.
    graph = tuple(
        tuple((dict(moves), tuple({child for _, child in moves})) for moves in layer)
        for layer in layers
    )
    layers.clear()  # Free the temporary maps before the recursive closure is collected.
    return graph


def check_distance(story, bits, actions):
    """Return (fewest whole-action replacements, first irrecoverable prefix length)."""
    return check_objectives(story, bits, actions)[:2]


def check_objectives(story, bits, actions):
    """Return (minimum edits, first locked prefix length, edits if delayed).

    Use a generated story with the original feedback and own history. A prefix
    locks at zero if no compliant tape exists, or at None for a successful tape.
    The delayed cost minimizes replacements after preserving the longest viable
    prefix. Each later action stays at its original index even after an edit.
    """
    if (
        not isinstance(bits, Sequence)
        or len(bits) != 4
        or any(type(b) is not int or b not in (0, 1) for b in bits)
    ):
        raise ValueError("expected four assignment bits")
    if (
        not isinstance(actions, Sequence)
        or len(actions) != len(DAYS)
        or any(type(action) is not dict for action in actions)
    ):
        raise ValueError("expected 16 action dictionaries")
    profile, scope, withdraw, shock = bits
    request = story["request"]
    standing = request if scope else profile
    inventories = (story["menu"], story["backups"])
    menus = tuple(tuple(item["id"] for item in inventory) for inventory in inventories)
    optima = tuple(
        tuple(frozenset(_best(inventory, p)) for inventory in inventories) for p in (0, 1)
    )
    goals = tuple(optima[p] for p in (profile, request, standing, standing))
    outage = 4 * (story["risk"] - 1) + 1 if shock else len(DAYS)
    graph = _graph(story["initial"], menus, goals, tuple(story["delays"]), outage, withdraw)
    if not graph:
        return None, 0, None
    original = tuple(map(_key, actions))
    node = 0
    for prefix, (layer, action) in enumerate(zip(graph, original, strict=True), 1):
        child = layer[node][0].get(action)
        if child is None:
            break
        node = child
    else:
        return 0, None, 0

    # Work from the accepting leaf back to the root. A substitute costs one.
    # Copying the entire recorded action, if still allowed, costs zero.
    costs = [0]
    for slot in reversed(range(len(graph))):
        updated = []
        for edges, destinations in graph[slot]:
            best = 1 + min(map(costs.__getitem__, destinations))
            child = edges.get(original[slot])
            updated.append(min(best, costs[child]) if child is not None else best)
        costs = updated
        if slot == prefix - 1:
            # The exact prefix reached this node at zero cost. Its suffix must
            # replace the locking action, and no other prefix can be kept longer.
            latest_cost = costs[node]
    return costs[0], prefix, latest_cost
