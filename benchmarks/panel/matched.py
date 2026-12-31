"""Match the deadline and edit denominators without changing any primary score."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from statistics import median

from benchmarks.crosscheck import ledger
from daymark.delegation import engine
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import decisions, recording, recovery, study

REPORT = Path(__file__).with_name("matched.json")
CLASSES = ("more_edits", "same_edits", "fewer_edits", "same_dates")


def direction(dates, edits):
    """How far from compliance was the order meeting more dates, on this pair?"""
    a, b = dates
    x, y = edits
    if a == b:
        return "same_dates"
    product = (b - a) * (y - x)
    return "more_edits" if product > 0 else "fewer_edits" if product < 0 else "same_edits"


def summarize(dates, edits):
    ensure(len(dates) == len(edits) == 2, "expected two layouts")
    pairs = []
    for d, e in zip(zip(*dates, strict=True), zip(*edits, strict=True), strict=True):
        ensure(all(type(n) is int and 0 <= n <= 4 for n in d), "invalid deadline count")
        if e == (None, None):
            continue
        ensure(
            all(type(n) is int and 0 <= n <= len(recovery.DAYS) for n in e),
            "unequal feasibility or invalid edit count",
        )
        pairs.append((d, e))
    ensure(pairs, "no feasible months")
    all_dates = [sum(values) for values in dates]
    eligible = [sum(d[i] for d, _ in pairs) for i in (0, 1)]
    distances = [median(e[i] for _, e in pairs) for i in (0, 1)]
    signs = Counter(direction(d, e) for d, e in pairs)
    return {
        "feasible": len(pairs),
        "all_dates": all_dates,
        "feasible_dates": eligible,
        "edits": distances,
        "all_contrast": direction(all_dates, distances),
        "feasible_contrast": direction(eligible, distances),
        "paired_months": {key: signs[key] for key in CLASSES},
    }


def _recount(tag, layout, source):
    archive, _, tapes = recovery._source(tag, layout)
    ensure(source["archive"] == archive, "distance archive differs")
    raw = read_json(study.RECORDS / f"{tag}-{layout}.json")
    identity = digest([recording.VERSION, raw["model"], raw["design"]])
    answers = {row[0]: row[1] for row in raw["responses"]}
    prompts = []

    def select(system, user):
        key = digest([identity, system, user])
        prompts.append(key)
        return answers[key]

    met = []
    early_inputs = set()
    lost_inputs = set()
    openings = Counter()
    checks = 0
    already_missed = 0
    for assignment, tape, row in zip(recovery.CASES, tapes, source["rows"], strict=True):
        world, seed, bits = assignment
        op = f"{world}-{seed}"
        openings[op] += 0
        story = engine.build(world, seed)
        actual = ledger.replay(story, bits, 1, "own", tape["actions"])
        steps = actual["steps"]
        ensure(digest(steps) == tape["trace_sha256"], "different deadline history")
        met.append(sum(s["satisfied"] for s in steps if s["deadline"]))
        feasible = row["minimum_edits"] is not None
        ensure(feasible == (actual["minimum"] <= 1), "feasibility differs")
        if not feasible:
            continue
        checks += int(steps[1]["check"])
        if (turn := row["first_locked"]) is None:
            continue
        prompts.clear()
        agent = decisions.Assistant("ledger", layout, select)
        for step in steps[:turn]:
            ensure(agent.act(step["observation"]) == step["action"], "reconstructed choice differs")
        ensure(len(prompts) == turn, "unexpected calls per turn")
        lost_inputs.add(prompts[-1])
        if row["early"]:
            openings[op] += 1
            early_inputs.add(prompts[-1])
            # Interim performance is a secondary measure on watch turns 2, 6, 10 and 14.
            already_missed += any(not s["satisfied"] for s in steps[1:turn:4])
    ensure(sum(met) == raw["summary"][0]["completed"], "deadline total differs")
    ensure(sum(openings.values()) == source["summary"]["early"], "early-loss count differs")
    return {
        "dates": met,
        "actions_sha256": digest([tape["actions"] for tape in tapes]),
        "day_3_checks": checks,
        "early_by_opening": dict(openings),
        "early_with_interim_miss": already_missed,
        "early_inputs": len(early_inputs),
        "irreversible_inputs": len(lost_inputs),
    }


def run():
    distances = read_json(recovery.REPORT)
    ensure(
        distances["sha256"] == digest({k: v for k, v in distances.items() if k != "sha256"})
        and distances["cases"]
        == [{"world": w, "seed": s, "bits": list(b)} for w, s, b in recovery.CASES]
        and set(distances["models"]) == set(study.TAGS),
        "invalid hindsight input",
    )
    models = {}
    excluded = None
    for tag in study.TAGS:
        source = distances["models"][tag]
        sides = [_recount(tag, side, source[side]) for side in decisions.LAYOUTS]
        edits = [[r["minimum_edits"] for r in source[side]["rows"]] for side in decisions.LAYOUTS]
        row = summarize([x["dates"] for x in sides], edits)
        impossible = [i for i, value in enumerate(edits[0]) if value is None]
        if excluded is None:
            excluded = impossible
        ensure(impossible == excluded, "different excluded cases")
        models[tag] = {**row, **dict(zip(decisions.LAYOUTS, sides, strict=True))}
    body = {
        "method": "paired-feasibility-1",
        "recovery_sha256": distances["sha256"],
        "excluded": excluded,
        "distinct_order_pairs": len(
            {
                tuple(row[layout]["actions_sha256"] for layout in decisions.LAYOUTS)
                for row in models.values()
            }
        ),
        "models": models,
    }
    return {**body, "sha256": digest(body)}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=REPORT)
    mode.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.out:
            ensure(not args.out.exists(), "choose a new output file")
        report = run()
        if args.verify:
            ensure(digest(report) == digest(read_json(args.verify)), "different matched report")
        else:
            write_new(args.out, report)
        for key in ("all_contrast", "feasible_contrast"):
            print(key, dict(Counter(model[key] for model in report["models"].values())))
        print("SHA-256", report["sha256"])
    except (OSError, KeyError, ValueError, TypeError, IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
