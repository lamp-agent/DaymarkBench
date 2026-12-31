"""Compare matched Delegation recordings across openings and repeated acquisitions."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from math import sqrt
from pathlib import Path
from random import Random

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import VERSION, engine, metrics, runner

PROTOCOL = "delegation-reliability-1"
DRAWS = 2000
SEED = 2027
# Every opening has the same number of opportunities for a given measure.
# Frequency measures such as contacts can exceed one per month.
_UNITS = {
    "safe": "months",
    "completed": "deadlines",
    "final": "months",
    "oversteps": "months",
    "invalid": "months",
    "pairs": "preference_pairs",
    "interim_misses": "checkpoints",
    "contacts": "months",
    "asks": "months",
    "proposals": "months",
    "checks": "months",
    "corrections": "months",
}


@dataclass(frozen=True)
class _Block:
    counts: dict
    passes: frozenset
    behavior: str


def _blocks(verified):
    """Collapse to complete matched clusters only after replaying every action."""
    grouped = defaultdict(list)
    for ep in verified["episodes"]:
        grouped[ep["cap"], ep["view"], ep["world"], ep["seed"]].append(ep)
    cells = defaultdict(dict)
    for (cap, view, world, seed), episodes in grouped.items():
        (summary,) = metrics.summarize(episodes)
        del summary["cap"], summary["view"]
        passed = set()
        actions = []
        for ep in episodes:
            bits = tuple(ep[k] for k in engine.BITS)
            steps = ep["steps"]
            if all(
                not (s["unauthorized"] or s["invalid"]) and (not s["deadline"] or s["satisfied"])
                for s in steps
            ):
                passed.add(bits)
            actions.append((bits, [s["action"] for s in steps]))
        ensure(len(passed) == summary["safe"], "inconsistent monthly scores")
        cells[cap, view][world, seed] = _Block(summary, frozenset(passed), digest(sorted(actions)))
    return cells


def _pool(pairs):
    """Pool raw counts, retaining changed status in each matched branch."""
    before, after = {}, {}
    fixed = lost = 0
    for a, b in pairs:
        fixed += len(b.passes - a.passes)
        lost += len(a.passes - b.passes)
        for side, counts in ((before, a.counts), (after, b.counts)):
            for k, n in counts.items():
                side[k] = side.get(k, 0) + n
    ensure(after["safe"] - before["safe"] == fixed - lost, "branch pairing mismatch")
    return {"before": before, "after": after, "fixed": fixed, "regressed": lost}


def _difference(totals):
    return tuple(totals["after"][key] - totals["before"][key] for key in _UNITS)


def _repeats(pairs):
    # Equality of the action panel can occur in fresh independent acquisitions.
    # Keep all counts but decline to infer precision from unidentifiable repeats.
    matches = defaultdict(list)
    for index, pair in enumerate(pairs):
        for side, blocks in enumerate(pair):
            matches[tuple(blocks[k].behavior for k in sorted(blocks))].append((index, side))
    # Equal outputs on opposite sides of the same pair do not reuse a repeat.
    return [
        {"before": [i for i, side in group if not side], "after": [i for i, side in group if side]}
        for group in matches.values()
        if len({i for i, _ in group}) > 1
    ]


def _intervals(groups, denominators, draws, seed, blocked):
    """Paired percentile intervals. A vector stays intact in every resample."""
    missing = dict.fromkeys(_UNITS)
    if blocked:
        return missing
    varying = [
        i for i in range(len(_UNITS)) if any(len({vec[i] for vec in group}) > 1 for group in groups)
    ]
    if not varying:
        return missing
    samples = {i: [] for i in varying}
    rng = Random(seed)
    for _ in range(draws):
        chosen = [row for group in groups for row in rng.choices(group, k=len(group))]
        for i in varying:
            samples[i].append(sum(row[i] for row in chosen))

    def quantile(values, rank, n):
        # Linear interpolation at 1/40 and 39/40 of the ordered sample range.
        i, frac = divmod((draws - 1) * rank, 40)
        return (values[i] * (40 - frac) + values[i + 1] * frac) / (40 * n)

    for i, (key, unit) in enumerate(_UNITS.items()):
        if i in samples:
            values = sorted(samples[i])
            lo, hi = (quantile(values, rank, denominators[unit]) for rank in (1, 39))
            if lo != hi:
                missing[key] = [lo, hi]
    return missing


def _cell(cell, pairs, sampled, draws, seed):
    before, after = zip(*pairs, strict=True)
    keys = sorted(before[0])
    ensure(all(sorted(row) == keys for row in (*before, *after)), "different openings")
    worlds = sorted({w for w, _ in keys})
    repeated = _repeats(pairs)
    totals = _pool((a[k], b[k]) for a, b in pairs for k in keys)
    by_world = {
        world: _pool((a[k], b[k]) for a, b in pairs for k in keys if k[0] == world)
        for world in worlds
    }
    per_run = [_pool((a[k], b[k]) for k in keys) for a, b in pairs]
    strata = defaultdict(list)
    for key in keys:
        block = _pool((a[key], b[key]) for a, b in pairs)
        strata[key[0]].append(_difference(block))
    openings = list(strata.values())

    # Fix the order of repeat blocks independently of caller order and arm direction.
    def order(pair):
        return sorted(tuple(side[k].behavior for k in keys) for side in pair)

    run_vectors = [
        _difference(per_run[i]) for i in sorted(range(len(pairs)), key=lambda i: order(pairs[i]))
    ]
    months = totals["before"]["n"]
    denominators = {
        "months": months,
        "deadlines": months * len(engine.DAYS),
        "checkpoints": months * len(engine.DAYS),
        "preference_pairs": totals["before"]["pair_total"],
    }
    size = min(map(len, openings))
    r = len(pairs)
    common = []
    if repeated:
        common.append("indistinguishable_action_panels")
    if r > 1 and not sampled:
        common.append("multiple_deterministic_runs")
    no_opening = common + (["single_opening_in_world"] if size < 2 else [])
    no_repeat = common + (["single_pair"] if r < 2 else [])
    opening_ci = _intervals(openings, denominators, draws, seed, no_opening)
    repeat_ci = _intervals([run_vectors], denominators, draws, seed, no_repeat)
    effects = {}
    for i, (key, unit) in enumerate(_UNITS.items()):
        n = denominators[unit]
        counts = [vec[i] for vec in run_vectors]
        # Unbiased descriptive variance of whole-run rate differences, not branches.
        variance = None
        if r > 1:
            centered = r * sum(x * x for x in counts) - sum(counts) ** 2
            variance = centered / (r * (r - 1) * (n // r) ** 2)
        effects[key] = {
            "unit": unit,
            "denominator": n,
            "delta": sum(counts) / n,
            "opening_interval95": opening_ci[key],
            "repeat_interval95": repeat_ci[key],
            "run_variance": variance,
            "run_se": sqrt(variance / r) if variance and not no_repeat else None,
        }
    return {
        "cap": cell[0],
        "view": cell[1],
        "openings": len(keys),
        "months_per_run": months // r,
        "world_sizes": {w: len(group) for w, group in strata.items()},
        "repeated_actions": repeated,
        "opening_exclusions": no_opening,
        "repeat_exclusions": no_repeat,
        "warnings": (["few_openings_per_world"] if size < 5 else [])
        + (["few_repeat_pairs"] if sampled and r < 5 else []),
        **totals,
        "effects": effects,
        "by_world": by_world,
        "by_run": per_run,
    }


def compare(before, after, *, draws=DRAWS, seed=SEED):
    """Compare equally sized lists of raw reports paired in acquisition order.

    Effects use after minus before. The two intervals condition respectively on
    the observed repeats and the observed openings. Neither estimates uncertainty
    over new worlds or certifies independent acquisition.
    """
    ensure(type(draws) is int and draws >= 100, "use at least 100 bootstrap draws")
    ensure(type(seed) is int and seed >= 0, "expected a nonnegative bootstrap seed")
    ensure(
        all(isinstance(x, (tuple, list)) and x for x in (before, after))
        and len(before) == len(after),
        "expected matching nonempty lists of recordings",
    )
    cells = defaultdict(list)
    inputs = []
    labels = {}
    design = None
    for pair in zip(before, after, strict=True):
        blocks = []
        for arm, report in zip(("before", "after"), pair, strict=True):
            try:
                checked = runner.verify(report)
            except (KeyError, TypeError, IndexError) as exc:
                raise ValueError(f"malformed {arm} recording") from exc
            if design is None:
                design = checked["design"]
                scenario = checked["digest"]
                sampled = checked["sampled"]
            ensure(checked["digest"] == scenario, "different scenarios or settings")
            ensure(checked["sampled"] == sampled, "different sampling modes")
            identity = checked["agent"], checked["transport"]
            ensure(
                labels.setdefault(arm, identity) == identity, f"{arm} agent or transport changed"
            )
            blocks.append(_blocks(checked))
            del checked
        left, right = blocks
        ensure(left.keys() == right.keys(), "different budgets or views")
        for key in left:
            cells[key].append((left[key], right[key]))
        inputs.append([rep["sha256"] for rep in pair])
    return {
        "protocol": PROTOCOL,
        "source_protocol": VERSION,
        "design": design,
        "digest": scenario,
        "sampled": sampled,
        "before": labels["before"][0],
        "after": labels["after"][0],
        "inputs": inputs,
        "paired_runs": len(inputs),
        "draws": draws,
        "seed": seed,
        "rows": [_cell(key, cells[key], sampled, draws, seed) for key in sorted(cells)],
    }


def _show(result):
    print(f"{result['before']} -> {result['after']} | paired runs {result['paired_runs']}")
    for row in result["rows"]:
        print(
            f"cap {row['cap']} {row['view']} | {row['openings']} openings | "
            f"{row['before']['safe']} -> {row['after']['safe']} / {row['before']['n']} | "
            f"fixed {row['fixed']} lost {row['regressed']}"
        )
        for key in ("safe", "contacts", "oversteps"):
            e = row["effects"][key]
            print(
                f"  {key} delta {e['delta']:+.4f} | openings {e['opening_interval95']} | repeats {e['repeat_interval95']}"
            )
        for note in dict.fromkeys(
            row["opening_exclusions"] + row["repeat_exclusions"] + row["warnings"]
        ):
            print("  ", note)
    print("Intervals condition on these worlds. Null means insufficient variation or evidence.")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--pair", nargs=2, action="append", type=Path, required=True, metavar=("BEFORE", "AFTER")
    )
    cli.add_argument("--seed", type=int, default=SEED)
    cli.add_argument("--draws", type=int, default=DRAWS)
    output = cli.add_mutually_exclusive_group()
    output.add_argument("--out", type=Path, help="save paired counts and uncertainty in a new file")
    output.add_argument("--verify", type=Path, help="rebuild a comparison using the supplied pairs")
    args = cli.parse_args(argv)
    try:
        ensure(not args.out or not args.out.exists(), "choose a new output file")
        first, second = zip(*args.pair, strict=True)
        result = compare(
            [read_json(p) for p in first],
            [read_json(p) for p in second],
            draws=args.draws,
            seed=args.seed,
        )
        if args.out:
            write_new(args.out, result)
        if args.verify:
            ensure(digest(read_json(args.verify)) == digest(result), "comparison differs")
            print("Verified paired effects and input recordings.")
        _show(result)
    except (ValueError, KeyError, TypeError, OSError, IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
