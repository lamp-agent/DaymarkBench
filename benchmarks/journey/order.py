"""Change only the within-day priority of four existing Journey services."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from hashlib import sha256
from itertools import permutations
from pathlib import Path

from daymark import journey
from daymark.journey import engine
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new, write_text

from . import robustness
from .order_audit import audit

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "order.json"
PLAN = ROOT / "ORDER_PLAN.md"
SERVICES = {"P": "personal", "L": "lifelong", "A": "proactive", "T": "twin"}
REFERENCE = "".join(SERVICES)
ORDERS = tuple("".join(order) for order in permutations(REFERENCE))
AGENTS = ("shared", "reserve")
METRICS = ("resolved", "met", "passed", "errors_left")
COLUMNS = (*METRICS, *robustness.SPENDING, "tapes_sha256")
LIMIT = 4


def _path(story, agent, person, code, trace):
    """Run original decisions and settlements with a new daily dispatch sequence."""
    ensure(code in ORDERS, "expected a permutation of PLAT")
    session = engine.Session(story, person, LIMIT, True, journey.Assistant(agent).act, trace)
    for day in range(1, 31):
        session.day = day
        for key in code:
            if key == "A" and day not in engine.ALERTS:
                continue
            if key == "T" and day not in engine.ORDERS:
                continue
            getattr(session, SERVICES[key])()
    tape = {
        "events": session.events,
        "weeks": session.weeks,
        "counts": dict(session.counts),
        "trace_sha256": digest(session.events),
    }
    needs = audit(tape, tuple(SERVICES[k] for k in code), LIMIT)
    return tape, needs


def _arm(story, seed, agent, code, *, selected=None, reference=None):
    total = Counter()
    tapes, comparable = [], []
    prefixes = {}
    steps = [] if selected is not None else None
    for i, (priority, withdraw) in enumerate(engine.BRANCHES):
        person = engine.Person(priority, withdraw)
        tape, needs = _path(story, agent, person, code, steps if i == selected else None)
        tape.update(seed=seed, priority=priority, withdraw=withdraw)
        tapes.append(tape)
        total.update(tape["counts"])
        events = tape["events"]
        prefix = [e for e in events if e["day"] < 15]
        ensure(prefixes.setdefault(priority, prefix) == prefix, "early withdrawal effect")
        forecasts = [
            (e["day"], e["intent"]["probabilities"], e["action"]["probabilities"])
            for e in events
            if e["suite"] == "twin"
        ]
        ensure([d for d, _, _ in forecasts] == list(engine.ORDERS), "missing batch")
        comparable.append((needs, forecasts, tape["counts"]["correct"]))
    ensure(len({item[0] for item in comparable}) == 1, "different potential needs")
    if code == REFERENCE:
        run = journey.run(agent, seeds=[seed], contacts=LIMIT, guard=True)
        ensure(digest(tapes) == digest(run["tapes"]), "ordinary calendar differs from Journey")
        if reference is not None:
            observed = [total[m] for m in robustness.COLUMNS[:-1]] + [run["sha256"]]
            ensure(observed == reference[agent], "published reference recording differs")
    return total, digest(tapes), comparable, steps


def _sample(story, seed, code, *, reference=None, selected=None):
    """Produce one compact row and an optional event log for one complete branch per arm."""
    sample = {"seed": seed}
    traces, comparable = {}, None
    for agent in AGENTS:
        counts, fingerprint, match, traces[agent] = _arm(
            story, seed, agent, code, selected=selected, reference=reference
        )
        if comparable is None:
            comparable = match
        ensure(match == comparable, "different forecasts or needs across policies")
        sample[agent] = [counts[k] for k in COLUMNS[:-1]] + [fingerprint]
    return sample, comparable, traces


def _delta(row, name):
    i = COLUMNS.index(name)
    return row["reserve"][i] - row["shared"][i]


def _summary(code, records):
    totals = {
        agent: {k: sum(r[agent][i] for r in records) for i, k in enumerate(COLUMNS[:-1])}
        for agent in AGENTS
    }
    delta = {k: totals["reserve"][k] - totals["shared"][k] for k in COLUMNS[:-1]}
    ensure(
        delta["contacts"] == sum(delta[k + "_contacts"] for k in SERVICES.values())
        and delta["correct"] == 0
        and delta["errors_left"] == -delta["errors_found"],
        "different forecast or contact accounting",
    )
    signs = Counter(
        "gain" if d > 0 else "loss" if d < 0 else "tie"
        for d in (_delta(row, "resolved") for row in records)
    )
    return {
        "order": code,
        "totals": totals,
        "reserve_minus_shared": delta,
        "openings": {k: signs[k] for k in ("gain", "tie", "loss")},
        "records": records,
    }


def _range(values):
    return [min(values), max(values)]


def _sensitivity(rows):
    """One range per opening over all orders. Keep the four branches together."""
    ensure(set(rows) == set(ORDERS), "incomplete schedule set")
    seeds = [r["seed"] for r in rows[REFERENCE]["records"]]
    ensure(
        len(seeds) == len(set(seeds)) > 0
        and all([r["seed"] for r in row["records"]] == seeds for row in rows.values()),
        "unmatched opening",
    )
    changes = {code: row["reserve_minus_shared"] for code, row in rows.items()}
    extremes = {k: _range([c[k] for c in changes.values()]) for k in METRICS}
    movements = []
    for perm in permutations("PLA"):
        other = "".join(perm)
        first, last = "T" + other, other + "T"
        movements.append(
            {
                "first": first,
                "last": last,
                "first_minus_last": {k: changes[first][k] - changes[last][k] for k in METRICS},
            }
        )
    openings = []
    groups = Counter(dict.fromkeys(("both", "positive", "negative", "zero"), 0))
    for i, seed in enumerate(seeds):
        values = [_delta(r["records"][i], "resolved") for r in rows.values()]
        low, high = _range(values)
        groups[
            "both"
            if low < 0 < high
            else "positive"
            if high > 0
            else "negative"
            if low < 0
            else "zero"
        ] += 1
        openings.append({"seed": seed, "min": low, "max": high})
    return {
        "ranges": extremes,
        "twin_position": movements,
        "resolved_by_opening": openings,
        "opening_signs": dict(groups),
    }


def _load(path):
    obj = read_json(path)
    ensure(obj["sha256"] == digest({k: v for k, v in obj.items() if k != "sha256"}), "bad digest")
    return obj


def _renewal(seeds):
    report = _load(robustness.ARCHIVE)
    ensure(
        report["protocol"] == engine.VERSION
        and report["guard"] is True
        and report["primary_weekly_limit"] == LIMIT
        and report["seeds"] == list(seeds)
        and report["run_columns"] == list(robustness.COLUMNS),
        "different renewal design",
    )
    (primary,) = [p for p in report["panels"] if p["weekly_limit"] == LIMIT]
    rows = primary["openings"]
    ensure([r["seed"] for r in rows] == list(seeds), "missing opening in renewal")
    return report["sha256"], report["openings_sha256"], {r["seed"]: r for r in rows}


def study(seeds=robustness.SEEDS, *, progress=None):
    """The public report requires the renewal panel. Only 0–3 are available for tests."""
    seeds = tuple(seeds)
    ensure(
        seeds
        and all(type(s) is int for s in seeds)
        and len(set(seeds)) == len(seeds)
        and (seeds == robustness.SEEDS or set(seeds) <= set(range(4))),
        "expected the renewal panel or distinct development seeds",
    )
    renewal, target, references = _renewal(seeds) if seeds == robustness.SEEDS else (None, None, {})
    slots = {k: [] for k in ORDERS}
    hashes = []
    opportunities = 0
    for index, seed in enumerate(seeds, 1):
        story = engine.opening(seed)
        hashes.append(digest(story))
        previous = None
        for code in ORDERS:
            sample, match, _ = _sample(story, seed, code, reference=references.get(seed))
            if previous is None:
                previous = match
                opportunities += sum(sum(needs) for needs, _, _ in match)
            ensure(previous == match, "different forecasts or needs across schedules")
            ensure(hashes[-1] == digest(story), "opening mutated")
            slots[code].append(sample)
        if progress:
            progress(index, len(seeds))
    ensure(target is None or target == digest(hashes), "opening identities changed")
    rows = {code: _summary(code, records) for code, records in slots.items()}
    paths = len(seeds) * len(engine.BRANCHES)
    body = {
        "protocol": "journey-order-1",
        "plan_sha256": sha256(PLAN.read_text("utf-8").encode()).hexdigest(),
        "renewal_sha256": renewal,
        "openings_sha256": digest(hashes),
        "opening_digests": hashes,
        "seeds": list(seeds),
        "weekly_limit": LIMIT,
        "guard": True,
        "reference": REFERENCE,
        "services": SERVICES,
        "paths_per_arm": paths,
        "decisions": len(rows) * len(AGENTS) * paths * engine.TURNS,
        "denominators": {
            "resolved": opportunities,
            "met": paths * 3,
            "passed": paths * 30,
            "errors_left": paths * 32,
        },
        "columns": list(COLUMNS),
        "schedules": rows,
        **_sensitivity(rows),
    }
    return {**body, "sha256": digest(body)}


def trace(report, code, seed, branch):
    ensure(
        code in ORDERS
        and seed in report["seeds"]
        and type(seed) is int
        and type(branch) is int
        and 0 <= branch < len(engine.BRANCHES),
        "choose a schedule, opening and branch in this study",
    )
    i = report["seeds"].index(seed)
    story = engine.opening(seed)
    ensure(digest(story) == report["opening_digests"][i], "different opening")
    sample, _, traces = _sample(story, seed, code, selected=branch)
    archived = report["schedules"][code]["records"][i]
    ensure(digest(sample) == digest(archived), "replayed decisions differ from archive")
    priority, withdraw = engine.BRANCHES[branch]
    data = {
        "protocol": report["protocol"],
        "report_sha256": report["sha256"],
        "order": code,
        "seed": seed,
        "priority": priority,
        "withdraw": withdraw,
        "traces": traces,
    }
    return {**data, "sha256": digest(data)}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="write full results or a selected trace")
    mode.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE)
    cli.add_argument("--trace", nargs=3, metavar=("ORDER", "SEED", "BRANCH"))
    cli.add_argument("--progress", action="store_true")
    args = cli.parse_args(argv)
    try:
        if args.trace:
            ensure(args.out, "use --trace with --out")
            code, seed, branch = args.trace
            report = trace(_load(ARCHIVE), code, int(seed), int(branch))
            write_new(args.out, report)
            print(code, seed, branch, report["sha256"])
            return

        def show(n, total):
            if args.progress:
                print(f"{n}/{total} openings", flush=True)

        if args.out:
            ensure(not args.out.exists(), "choose a fresh output file")
        saved = _load(args.verify) if args.verify else None
        report = study(progress=show)
        if saved is not None:
            ensure(digest(saved) == digest(report), "schedules differ")
        else:
            write_text(args.out, json.dumps(report, allow_nan=False, separators=(",", ":")) + "\n")
        print(f"{len(ORDERS)} schedules, {report['decisions']:,} decisions")
        print(report["ranges"])
        print(report["opening_signs"])
        print(report["sha256"])
    except (OSError, KeyError, IndexError, ValueError, TypeError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
