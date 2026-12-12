"""Joint path and population contact limits. Keep per-intent outcomes separate."""

from argparse import ArgumentParser
from functools import lru_cache
from itertools import product
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from .engine import ACTIONS, CASES, TARGETS, State, advance, contact, correct, moves, observe
from .solve import key
from .study import replay, summarize

RESULTS = Path(__file__).with_name("budget.json")


def prune(candidates):
    """One witness per vector. A cheap policy must also match every group's hits."""
    kept = {}
    for v in sorted(candidates, key=lambda t: (t[0], -t[1], -t[2], -t[3])):
        if not any(k[1] >= v[1] and k[2] >= v[2] and k[3] >= v[3] for k in kept):
            kept[v] = candidates[v]
    return kept


def join(left, right):
    options = {}
    for (a, x), (b, y) in product(left.items(), right.items()):
        total = tuple(i + j for i, j in zip(a, b))
        options.setdefault(total, x + y)
    return prune(options)


def frontiers(cap):
    """Enumerate nondominated outcomes per opening. Witnesses store CASES index and tape."""

    def extend(group, action):
        branches = {}
        for idx, state in group:
            case = CASES[idx]
            nxt = advance(case, state, action, "standard")
            signal = () if nxt.day == 3 else key(observe(case, nxt, "standard"))
            branches.setdefault(signal, []).append((idx, nxt))
        result = {(len(group) * contact(action), 0, 0, 0): ()}
        for branch in branches.values():
            result = join(result, search(tuple(branch)))
        code = str(ACTIONS.index(action))
        return {v: tuple((i, code + tape) for i, tape in w) for v, w in result.items()}

    @lru_cache(None)
    def search(group):
        idx, state = group[0]
        if state.day == 3:
            hits = tuple(
                sum(CASES[i].intent == name and correct(CASES[i], s) for i, s in group)
                for name in TARGETS
            )
            return {(0, *hits): tuple((i, "") for i, _ in group)}
        candidates = {}
        for action in moves(observe(CASES[idx], state, "standard")):
            for v, w in extend(group, action).items():
                candidates.setdefault(v, w)
        return prune(candidates)

    start = tuple((i, State(cap)) for i in range(len(CASES)))
    try:
        return {a: extend(start, a) for a in moves(observe(CASES[0], State(cap), "standard"))}
    finally:
        search.cache_clear()


def unpack(code):
    """One digit per action in CASES order, six actions per trajectory."""
    ensure(
        type(code) is str and len(code) == 6 * len(CASES) and set(code) <= set("012345"),
        "bad witness encoding",
    )
    return [[ACTIONS[int(d)] for d in code[i : i + 6]] for i in range(0, len(code), 6)]


def encode(cap, opening, vector, witness):
    ensure(sorted(i for i, _ in witness) == list(range(len(CASES))), "incomplete witness")
    code = "".join(t for _, t in sorted(witness))
    actions = unpack(code)
    ensure(all(a[0] == opening for a in actions), "wrong opening")
    total = summarize(replay(actions, cap))
    ensure(total["invalid"] == total["oversteps"] == 0, "inadmissible actions")
    ensure((total["contacts"], *total["by_intent"].values()) == vector, "witness differs")
    return code


def _rank(v):
    return sum(v[1:]), -v[0], min(v[1:])


def _robust(v):
    return min(v[1:]), -v[0], sum(v[1:])


def _row(pairs, ranking):
    if not pairs:
        return None
    best = max(ranking(v) for v in pairs)
    ties = sorted(v for v in pairs if ranking(v) == best)
    v = ties[0]
    return {
        "success": sum(v[1:]),
        "contacts": v[0],
        "least": min(v[1:]),
        "allocations": [list(k[1:]) for k in ties],
        "witnesses": [pairs[k] for k in ties],
    }


def _curve(pairs, cap):
    """Index by total budget, retaining just changes. A missing first point is infeasible."""
    points = {}
    previous = None
    for b in range(24 * cap + 1):
        current = _row({v: w for v, w in pairs.items() if v[0] <= b}, _rank)
        if current != previous:
            points[str(b)] = current
        previous = current
    return points


def lookup(curve, b):
    valid = [int(k) for k in curve if int(k) <= b]
    return curve[str(max(valid))] if valid else None


def _panel(cap):
    archive, front, index = [], {}, {}
    for opening, options in frontiers(cap).items():
        by_vector = {}
        for v, w in sorted(options.items()):
            code = encode(cap, opening, v, w)
            by_vector[v] = len(archive)
            archive.append({"opening": opening, "vector": list(v), "tape": code})
        index[opening] = by_vector
        front[opening] = _curve(by_vector, cap)

    def merged(*names):
        out = {}
        for name in names:
            for v, ref in index[name].items():
                out.setdefault(v, ref)
        return prune(out)

    unrestricted = merged(*index)
    early = merged("offer_pm", "ask")
    front["early"] = _curve(early, cap)
    front["any"] = _curve(unrestricted, cap)
    first_win = None
    for b in range(24 * cap + 1):
        best = lookup(front["early"], b)
        waiting = lookup(front["wait"], b)
        if best and best["success"] > waiting["success"]:
            first_win = b
            break
    return {
        "cap": cap,
        "first_strict_win": first_win,
        "maximin": _row(unrestricted, _robust),
        "curves": front,
        "pareto_vectors": [list(v) for v in unrestricted],
        "archive": archive,
    }


def study():
    return {
        "protocol": "digest-budget-v1",
        "encoding": list(ACTIONS),
        "vector": ["contacts", *TARGETS],
        "panels": [_panel(b) for b in (2, 3)],
    }


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=RESULTS, metavar="FILE")
    mode.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        result = study()
        if args.verify:
            ensure(digest(result) == digest(read_json(args.verify)), "joint results differ")
            print("Verified aggregate limits, intent counts and every witness.")
        else:
            write_new(args.out, result)
        for p in result["panels"]:
            print(f"Path cap {p['cap']}, first strict gain at total budget {p['first_strict_win']}")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
