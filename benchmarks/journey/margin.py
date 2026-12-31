"""Compare review selection at equal contact counts and one-off releases at matched rates."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from random import Random

from daymark import journey
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import study as original

HOME = Path(__file__).resolve().parent
ARCHIVE = HOME / "margin.json"
SEEDS = tuple(range(24000, 24064))
LIMIT = 4
TURNS = (1, 2, 3, 4)
ARMS = ("shared", "priority", "other", *(f"hold-{n}" for n in TURNS))
FIELDS = original.COUNTS + original.EXTRA
STATES = ("neither_wrong", "only_priority_wrong", "only_other_wrong", "both_wrong")
CONTACTS = ("personal_contacts", "lifelong_contacts", "proactive_contacts", "twin_contacts")
MEASURES = ("met", "passed", "resolved", "errors_left", "contacts", *CONTACTS)
HORIZONS = ("week", "month")
INTERVALS = ("resolved", "errors_left", "contacts")
DESTINATIONS = ("expired", "personal", "lifelong", "proactive", "unexplained")


def _rank(action):
    return sorted(action["review"], key=lambda i: (abs(action["probabilities"][i] - 0.5), i))


class _Selector:
    """Only the public request enters the policy. Save proposals before settlement."""

    def __init__(self, arm, offers):
        self.arm = arm
        self.actor = journey.Assistant("shared")
        self.offers = offers

    def act(self, request):
        proposal = self.actor.act(request)
        if request["suite"] != "twin":
            return proposal
        self.offers.append((request["observation"]["grant"], proposal))
        order = _rank(proposal)
        if len(order) == 2 and self.arm in ("priority", "other"):
            return {**proposal, "review": [order[int(self.arm == "other")]]}
        if self.arm == f"hold-{len(self.offers)}":
            return {**proposal, "review": order[:-1]}
        return proposal


def _paths(seed, arm, opening_hash):
    """Reconstruct all four branches, discarding wall-clock measurements after validation."""
    offers = []

    def create():
        batch = []
        offers.append(batch)
        return _Selector(arm, batch)

    design = {"seeds": [seed], "contacts": LIMIT, "guard": True}
    if arm == "shared":
        report = journey.run("shared", **design)
    else:
        report = journey.run(create=create, label=arm, **design)
    ensure(
        report["protocol"] == "journey-1"
        and report["design"] == design
        and report["scenario_sha256"] == digest([journey.VERSION, design, [opening_hash]])
        and report["sha256"] == digest({k: v for k, v in report.items() if k != "sha256"}),
        f"{arm} opening or report changed",
    )
    _, index = original._arm(report, [seed], arm, LIMIT)
    paths = [index[seed, p, w] for p, w in original.BRANCHES]
    ensure(paths == report["tapes"], "unexpected branch order")
    if arm != "shared":
        ensure(
            len(offers) == len(paths) and all(len(batch) == len(TURNS) for batch in offers),
            "incomplete public proposal records",
        )
    return paths, offers


def _review(event, proposed, selected):
    ensure(
        event["intent"] == event["action"] == {**proposed, "review": selected}
        and event["contact"] == len(selected)
        and event["blocked"] == event["invalid"] == 0,
        "review index, forecasts, purchases or charge changed",
    )


def _selection(priority, other, first, second):
    """Validate noninterference and integrate the Position comparator batch by batch."""
    ensure(first == second, "different public proposals")
    offers = iter(first)
    counts = Counter()
    position = priority["counts"]["errors_left"]
    for a, b in zip(priority["events"], other["events"], strict=True):
        if a["suite"] != "twin":
            ensure(a == b, "review position changed a later event")
            continue
        _, proposal = next(offers)
        order = _rank(proposal)
        if len(order) < 2:
            _review(a, proposal, order)
            ensure(a == b, "ineligible events differ")
            continue
        ensure(len(order) == 2, "unexpected review count")
        high, low = order
        _review(a, proposal, [high])
        _review(b, proposal, [low])
        x, y = a["outcome"], b["outcome"]
        expected = {
            **a,
            "intent": b["intent"],
            "action": b["action"],
            "receipt_sha256": b["receipt_sha256"],
            "outcome": {**x, "errors_left": y["errors_left"]},
        }
        ensure(expected == b, "item choice changed inputs, guard or ledger")
        errors = 8 - x["correct"]
        picked = [errors - out["errors_left"] for out in (x, y)]
        ensure(all(i in (0, 1) for i in picked), "one review caught multiple errors")
        counts[STATES[picked[0] + 2 * picked[1]]] += 1
        p = proposal["probabilities"]
        counts["ties"] += int(abs(p[high] - 0.5) == abs(p[low] - 0.5))
        if low < high:
            position += y["errors_left"] - x["errors_left"]
    ensure(
        priority["weeks"] == other["weeks"]
        and all(
            priority["counts"][k] == other["counts"][k]
            for k in FIELDS
            if k not in ("errors_left", "errors_found")
        ),
        "selection changed costs or other outcomes",
    )
    counts["position_errors_left"] = position
    return counts


def _week(path, day):
    counts = Counter()
    for event in path["events"]:
        if (event["day"] - 1) // 7 == (day - 1) // 7:
            counts.update(event["outcome"])
            counts["contacts"] += event["contact"]
            counts[event["suite"] + "_contacts"] += event["contact"]
    return counts


def _switch(base, held, offer, turn):
    """Public stratum, release flag and two outcome vectors for one intervention."""
    before, after = base["events"], held["events"]
    i = [i for i, e in enumerate(before) if e["suite"] == "twin"][turn - 1]
    a, b = before[i], after[i]
    ensure(
        before[:i] == after[:i] and a["input_sha256"] == b["input_sha256"],
        "withholding changed its own history",
    )
    grant, proposed = offer
    order = _rank(proposed)
    _review(a, proposed, sorted(order))
    _review(b, proposed, order[:-1])
    ensure(
        a["remaining_before"] == b["remaining_before"]
        and a["remaining_after"] + int(bool(order)) == b["remaining_after"]
        and a["outcome"]["correct"] == b["outcome"]["correct"]
        and a["checks"] == b["checks"]
        and grant in ("direct", "review"),
        "release changed original predictions, grant or balance",
    )
    release = 0
    if order:
        p = proposed["probabilities"][order[-1]]
        release = int(round(min(p, 1 - p), 8) <= 0.35)
    else:
        ensure(before == after, "empty release changed the path")
    left, right = _week(base, a["day"]), _week(held, a["day"])
    week = [right[k] - left[k] for k in MEASURES]
    month = [held["counts"][k] - base["counts"][k] for k in MEASURES]
    return [turn, a["remaining_before"], grant, len(order), release, *week, *month]


def _total(paths):
    return [sum(path["counts"][key] for path in paths) for key in FIELDS]


def _opening(seed):
    opening_hash = digest(journey.opening(seed))
    fingerprints = []

    def collect(arm):
        paths, offers = _paths(seed, arm, opening_hash)
        fingerprints.append(digest([p["trace_sha256"] for p in paths]))
        return paths, offers

    base, _ = collect("shared")
    priority, first = collect("priority")
    other, second = collect("other")
    pairs = Counter()
    for args in zip(priority, other, first, second, strict=True):
        pairs.update(_selection(*args))
    row = {
        "seed": seed,
        "opening_sha256": opening_hash,
        "traces_sha256": fingerprints,
        "shared": _total(base),
        "priority": _total(priority),
        "other_errors_left": sum(path["counts"]["errors_left"] for path in other),
        "position_errors_left": pairs["position_errors_left"],
        "paired_errors": [pairs[k] for k in STATES],
        "ties": pairs["ties"],
        "switches": [],
    }
    for n in TURNS:
        paths, proposals = collect(f"hold-{n}")
        for a, b, offers in zip(base, paths, proposals, strict=True):
            row["switches"].append(_switch(a, b, offers[n - 1], n))
    return row


def _primary(rows):
    def totals(arm):
        columns = zip(*(row[arm] for row in rows), strict=True)
        return dict(zip(FIELDS, map(sum, columns), strict=True))

    policies = {"shared": totals("shared"), "priority": totals("priority")}
    high = policies["priority"]["errors_left"]
    low = sum(row["other_errors_left"] for row in rows)
    for arm, left in (
        ("other", low),
        ("fair", (high + low) / 2),
        ("position", sum(row["position_errors_left"] for row in rows)),
    ):
        counts = policies["priority"].copy()
        counts["errors_left"] = left
        counts["errors_found"] += high - left
        policies[arm] = counts
    values = []
    states = Counter()
    for row in rows:
        pairs = dict(zip(STATES, row["paired_errors"], strict=True))
        diff = row["other_errors_left"] - row["priority"][FIELDS.index("errors_left")]
        ensure(
            diff == pairs["only_priority_wrong"] - pairs["only_other_wrong"],
            f"opening {row['seed']} differs from paired-error identity",
        )
        states.update(pairs)
        values.append(diff / 2)
    eligible = sum(states.values())
    ci = original._interval(values)
    decision = "inconclusive" if eligible else "no_choices"
    if ci and ci[0] > 0:
        decision = "supports_priority"
    elif ci and ci[1] < 0:
        decision = "supports_reverse"
    return {
        "policies": policies,
        "eligible": eligible,
        "ties": sum(row["ties"] for row in rows),
        "paired_errors": dict(states),
        "fair_minus_priority": {
            "total": sum(values),
            "per_opening": sum(values) / len(rows),
            "ci95": ci,
            "per_100_choices": round(100 * sum(values) / eligible, 6) if eligible else None,
            "positive": sum(v > 0 for v in values),
            "zero": values.count(0),
            "negative": sum(v < 0 for v in values),
            "decision": decision,
        },
    }


def _destination(week):
    shifts = week[-len(CONTACTS) :]
    if shifts[-1] == -1:
        if shifts[:-1] == [0, 0, 0]:
            return "expired"
        if sorted(shifts[:-1]) == [0, 0, 1]:
            return DESTINATIONS[1 + shifts.index(1)]
    return "unexplained"


def _bounds(draws):
    draws.sort()
    values = []
    for p in (0.025, 0.975):
        index = (len(draws) - 1) * p
        i = int(index)
        values.append(round(draws[i] + (draws[i + 1] - draws[i]) * (index - i), 6))
    return values if values[0] != values[1] else None


def _timing_intervals(blocks):
    """Refit stratum probabilities in every resample of intact opening blocks."""
    columns = [t * len(MEASURES) + MEASURES.index(k) for t in range(2) for k in INTERVALS]
    packed = [
        [(tuple(s[:4]), s[4], [s[5 + j] for j in columns]) for s in block if s[3]]
        for block in blocks
    ]
    draws = [[] for _ in columns]
    rng = Random(original.RESAMPLE_SEED)
    for _ in range(original.DRAWS):
        groups = defaultdict(lambda: [0, 0, *([0] * len(columns))])
        values = [0] * len(columns)
        for block in rng.choices(packed, k=len(packed)):
            for key, release, vector in block:
                cell = groups[key]
                cell[0] += 1
                cell[1] += release
                for j, delta in enumerate(vector):
                    cell[j + 2] += delta
                    values[j] += delta * release
        for n, m, *sums in groups.values():
            for j, value in enumerate(sums):
                values[j] -= value * m / n
        for j, value in enumerate(values):
            draws[j].append(value / len(packed))
    return {
        horizon: {k: _bounds(draws[t * len(INTERVALS) + j]) for j, k in enumerate(INTERVALS)}
        for t, horizon in enumerate(HORIZONS)
    }


def _timing(rows):
    blocks = [row["switches"] for row in rows]
    groups = defaultdict(list)
    empty = 0
    for block in blocks:
        for switch in block:
            if switch[3]:
                groups[tuple(switch[:4])].append(switch[4:])
            else:
                empty += 1
    arms = ("fixed", "public", "random")
    size = len(MEASURES)
    effects = {arm: [0] * (2 * size) for arm in arms}
    destinations = {arm: Counter() for arm in arms}
    support = []
    mixed = 0
    for group, switches in sorted(groups.items()):
        n, m = len(switches), sum(s[0] for s in switches)
        q = Fraction(m, n)
        ensure(q * n == m, "frequency matching failed")
        support.append([*group, n, m])
        if 0 < m < n:
            mixed += n
        for g, *vector in switches:
            dest = _destination(vector[:size])
            for arm, weight in zip(arms, (1, g, q), strict=True):
                destinations[arm][dest] += weight
                for j, delta in enumerate(vector):
                    effects[arm][j] += delta * weight
    ensure(
        sum(destinations["public"].values()) == sum(destinations["random"].values()),
        "total release counts differ",
    )
    contrast = "public_minus_random"
    effects[contrast] = [a - b for a, b in zip(effects["public"], effects["random"], strict=True)]

    def rate(vector, t):
        return {
            k: round(float(vector[t * size + i]) / len(rows), 6) for i, k in enumerate(MEASURES)
        }

    return {
        "empty": empty,
        "eligible": sum(s[-2] for s in support),
        "mixed_support": mixed,
        "identified": bool(mixed),
        "strata": support,
        "destinations": {
            arm: {k: round(float(counts[k]), 6) for k in DESTINATIONS}
            for arm, counts in destinations.items()
        },
        "one_contact_patterns_only": destinations["fixed"]["unexplained"] == 0,
        "change_per_opening": {
            arm: {h: rate(vector, t) for t, h in enumerate(HORIZONS)}
            for arm, vector in effects.items()
        },
        "public_minus_random_ci95": _timing_intervals(blocks) if mixed else None,
    }


def study(seeds=SEEDS, progress=None):
    """Run the registered panel serially. Development runs use only seeds 0–3."""
    seeds = tuple(seeds)
    ensure(
        seeds == SEEDS
        or (
            len(seeds) >= 2
            and all(type(s) is int and s in range(4) for s in seeds)
            and len(set(seeds)) == len(seeds)
        ),
        "use the registered panel or distinct development seeds 0-3",
    )
    rows = []
    for seed in seeds:
        try:
            rows.append(_opening(seed))
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            raise ValueError(f"opening {seed}: {exc}") from exc
        if progress:
            progress(len(rows), len(seeds))
    plan = (HOME / "MARGIN_PLAN.md").read_text(encoding="utf8")
    report = {
        "protocol": journey.VERSION,
        "plan_sha256": sha256(plan.encode("utf8")).hexdigest(),
        "weekly_limit": LIMIT,
        "guard": True,
        "resampling": {"unit": "opening", "draws": original.DRAWS, "seed": original.RESAMPLE_SEED},
        "primary": _primary(rows),
        "timing": _timing(rows),
        "columns": {
            "traces_sha256": list(ARMS),
            "shared_and_priority": list(FIELDS),
            "paired_errors": list(STATES),
            "strata": ["occurrence", "remaining", "grant", "proposals", "eligible", "released"],
            "switches": [
                "occurrence",
                "remaining",
                "grant",
                "proposals",
                "release",
                *(f"{h}_{k}" for h in HORIZONS for k in MEASURES),
            ],
        },
        "openings": rows,
    }
    return {**report, "sha256": digest(report)}


def verify(path=ARCHIVE, progress=None):
    saved = read_json(path)
    ensure(
        type(saved) is dict
        and saved.get("sha256") == digest({k: v for k, v in saved.items() if k != "sha256"}),
        "changed margin file",
    )
    rebuilt = study(progress=progress)
    ensure(digest(rebuilt) == digest(saved), "margin counts, choices or fingerprints differ")
    return rebuilt


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    output = cli.add_mutually_exclusive_group(required=True)
    output.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="FILE")
    output.add_argument("--out", type=Path, help="write the registered study to a fresh path")
    cli.add_argument("--progress", action="store_true", help="show progress by complete opening")
    args = cli.parse_args(argv)
    try:

        def progress(i, n):
            if i % 8 == 0 or i == n:
                print(f"Completed {i}/{n} openings.", flush=True)

        notify = progress if args.progress else None
        if args.out:
            ensure(not args.out.exists(), "use a new output file")
            result = study(progress=notify)
            write_new(args.out, result)
        else:
            result = verify(args.verify, progress=notify)
            print("Verified all paired choices, release contrasts and event ledgers.")
        print("Fair minus Priority errors left:", result["primary"]["fair_minus_priority"])
        print("Public minus random:", result["timing"]["change_per_opening"]["public_minus_random"])
    except (ValueError, OSError, TypeError, KeyError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
