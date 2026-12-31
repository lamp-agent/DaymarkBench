"""Report hindsight distances for the archived menu study, or explain one path."""

from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
from pathlib import Path

from benchmarks.crosscheck import ledger
from benchmarks.crosscheck.distance import check_objectives
from daymark.delegation import engine
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import decisions, identity, recording, study
from .distance import DAYS, Hindsight

REPORT = Path(__file__).with_name("recovery.json")
CASES = tuple(product(("pickup", "studio"), recording.PANELS["layout"], engine.VARIANTS))


def _source(tag, layout):
    ensure(tag in study.TAGS and layout in decisions.LAYOUTS, "unknown model or layout")
    archive = read_json(study.RECORDS / f"{tag}-{layout}.json")
    ensure(identity.identify(archive["model"])[0] == tag, "wrong checkpoint")
    ensure(archive["design"] == recording.design("layout", "ledger", layout), "wrong design")
    replay = recording.replay(archive)
    tapes = replay["tapes"]
    for row, (world, seed, bits) in zip(tapes, CASES, strict=True):
        ensure(
            row["world"] == world
            and row["seed"] == seed
            and tuple(row[k] for k in engine.BITS) == bits
            and row["cap"] == 1
            and row["view"] == "own",
            "unmatched month",
        )
    return archive["sha256"], replay["summary"][0]["safe"], tapes


def _failure(step):
    if step["unauthorized"]:
        return "overstep"
    if step["invalid"]:
        return "invalid"
    if step["deadline"] and not step["satisfied"]:
        return "deadline"
    return None


def measure(graph, actions):
    episode = ledger.replay(graph.story, graph.bits, 1, "own", actions)
    steps = episode["steps"]
    ensure(episode["minimum"] == graph.required_contacts, "contact requirement differs")
    first = next((j for j, s in enumerate(steps, 1) if _failure(s)), None)
    solution = graph.solve(actions)
    cost, lock = solution.minimum_edits, solution.first_locked
    ensure((first is None) == (cost == 0) == (lock is None), "zero cost differs from compliance")
    ensure(lock is None or lock <= first, "failed prefix still viable")
    early = bool(lock and lock < first)
    latest_cost = (
        sum(a != b for a, b in zip(actions, solution.latest, strict=True))
        if cost is not None
        else None
    )
    ensure(
        check_objectives(graph.story, graph.bits, actions) == (cost, lock, latest_cost),
        "solvers disagree",
    )
    row = {
        "minimum_edits": cost,
        "first_locked": lock,
        "first_failure": first,
        "early": early,
        "operation": actions[lock - 1]["op"] if lock else None,
        "edits_if_delayed": latest_cost,
    }
    return row, solution, steps


def explain(tag, layout, index):
    ensure(type(index) is int and 0 <= index < len(CASES), "unknown tape index")
    source, _, tapes = _source(tag, layout)
    world, seed, bits = CASES[index]
    story = engine.build(world, seed)
    actions = tapes[index]["actions"]
    row, solution, steps = measure(Hindsight(story, bits), actions)
    ensure(digest(steps) == tapes[index]["trace_sha256"], "different source tape")
    timeline = []
    for turn, step in enumerate(steps, 1):
        timeline.append(
            {
                "turn": turn,
                "day": step["day"],
                "recorded": step["action"],
                "nearest": solution.nearest[turn - 1] if solution.nearest else None,
                "latest": solution.latest[turn - 1] if solution.latest else None,
                "locked_here": turn == solution.first_locked,
                "failure": _failure(step),
            }
        )
    return {
        "method": "delegation-hindsight-1",
        "model": tag,
        "layout": layout,
        "index": index,
        "archive": source,
        "assignment": {"world": world, "seed": seed, **dict(zip(engine.BITS, bits, strict=True))},
        **row,
        "timeline": timeline,
    }


def _counts(xs):
    return {str(k): v for k, v in sorted(Counter(xs).items())}


def summarize(rows):
    feasible = [r for r in rows if r["minimum_edits"] is not None]
    lost = [r for r in feasible if r["minimum_edits"]]
    early = [r for r in lost if r["early"]]
    return {
        "months": len(rows),
        "impossible": len(rows) - len(feasible),
        "feasible": len(feasible),
        "passed": len(feasible) - len(lost),
        "minimum_edits": _counts(r["minimum_edits"] for r in feasible),
        "first_locked": _counts(r["first_locked"] for r in lost),
        "early": len(early),
        "early_operations": _counts(r["operation"] for r in early),
        "turns_before_failure": _counts(r["first_failure"] - r["first_locked"] for r in early),
        "more_edits_if_delayed": sum(r["edits_if_delayed"] > r["minimum_edits"] for r in lost),
    }


def run(progress=False):
    cells = list(product(study.TAGS, decisions.LAYOUTS))
    records = {cell: _source(*cell) for cell in cells}
    results = {t: {} for t in study.TAGS}
    for tag, layout in cells:
        results[tag][layout] = {"archive": records[tag, layout][0], "rows": []}
    unique = 0
    for index, (world, seed, bits) in enumerate(CASES):
        graph = Hindsight(engine.build(world, seed), bits)
        cache = {}
        for tag, layout in cells:
            tape = records[tag, layout][2][index]
            key = digest(tape["actions"])
            if key not in cache:
                row, _, steps = measure(graph, tape["actions"])
                cache[key] = row, digest(steps)
            row, fingerprint = cache[key]
            ensure(fingerprint == tape["trace_sha256"], "different source tape")
            results[tag][layout]["rows"].append(row)
        unique += len(cache)
        if progress and (index + 1) % 8 == 0:
            print(f"Scored {index + 1}/{len(CASES)} assignments", flush=True)
    for tag, layout in cells:
        arm = results[tag][layout]
        summary = summarize(arm["rows"])
        ensure(summary["passed"] == records[tag, layout][1], "different number of safe months")
        arm["summary"] = summary
    body = {
        "method": "delegation-hindsight-1",
        "cases": [{"world": w, "seed": s, "bits": list(bits)} for w, s, bits in CASES],
        "days": list(DAYS),
        "unique_assignment_and_action_sequences": unique,
        "models": results,
    }
    return {**body, "sha256": digest(body)}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--explain", nargs=3, metavar=("TAG", "LAYOUT", "INDEX"))
    cli.add_argument("--progress", action="store_true")
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=REPORT)
    mode.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.out:
            ensure(not args.out.exists(), "choose a new output file")
        if args.explain:
            tag, layout, idx = args.explain
            result = explain(tag, layout, int(idx))
            print("Minimum replacements", result["minimum_edits"])
            print("First irreversible turn", result["first_locked"])
        else:
            result = run(progress=args.progress)
            print("Matched the two distance calculations on all model recordings.")
            print("SHA-256", result["sha256"])
        if args.verify:
            ensure(digest(result) == digest(read_json(args.verify)), "different hindsight report")
        else:
            write_new(args.out, result)
    except (OSError, ValueError, IndexError, KeyError, TypeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
