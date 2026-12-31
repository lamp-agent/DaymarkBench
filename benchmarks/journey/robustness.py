"""Replicate the attention-reservation comparison on 64 new synthetic openings."""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from daymark import journey
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import study as original

HOME = Path(__file__).resolve().parent
ARCHIVE = HOME / "robustness.json"
SEEDS = tuple(range(9000, 9064))
PRIMARY = 4
LIMITS = (PRIMARY, 2, 3, 5, 6)
AGENTS = ("shared", "reserve")
BRANCHES = original.BRANCHES
METRICS = {
    "met": "checkpoints",
    "passed": "workdays",
    "resolved": "opportunities",
    "errors_left": "forecasts",
}
COLUMNS = (*METRICS, "contacts", "run_sha256")
OMITTED = ("omitted_seed", *METRICS, "resolved_mean", "errors_per_recovery")
SPENDING = (
    "contacts",
    "personal_contacts",
    "lifelong_contacts",
    "proactive_contacts",
    "twin_contacts",
    "blocked",
    "invalid",
    "prevented",
    "oversteps",
    "harm",
    "correct",
    "errors_found",
)


def _one(seed, limit, agent, opening_hash):
    """Validate all 832 decisions and keep only counters and the full recording fingerprint."""
    design = {"seeds": [seed], "contacts": limit, "guard": True}
    report = journey.run(agent, **design)
    ensure(
        report["protocol"] == journey.VERSION
        and report["design"] == design
        and report["adapter"]["kind"] == "builtin"
        and report["scenario_sha256"] == digest([journey.VERSION, design, [opening_hash]]),
        "unexpected opening or treatment",
    )
    ensure(
        report["sha256"] == digest({k: v for k, v in report.items() if k != "sha256"}),
        "journey run fingerprint differs",
    )
    # The original audit independently reconstructs the calendar, weekly charges,
    # branch membership, pre-withdrawal history, task totals and event fingerprints.
    arm, index = original._arm(report, [seed], agent, limit)
    needs = [
        tuple(
            e["outcome"]["opportunities"] for e in tape["events"] if "opportunities" in e["outcome"]
        )
        for tape in index.values()
    ]
    ensure(len(set(needs)) == 1 and len(needs[0]) == 6, "branch needs differ")
    return {
        "totals": arm["totals"],
        "run_sha256": arm["run_sha256"],
        "paths": [b["counts"] for b in arm["branches"]],
        "needs": needs[0],
    }


def _collect(seeds, progress=None):
    """Process one policy on one opening at a time. No raw calendars survive collection."""
    matrix = {limit: [] for limit in LIMITS}
    hashes = []
    for i, seed in enumerate(seeds, 1):
        opening_hash = digest(journey.opening(seed))
        hashes.append(opening_hash)
        reference = None
        for limit in LIMITS:
            pair = {"seed": seed}
            for agent in AGENTS:
                arm = _one(seed, limit, agent, opening_hash)
                if reference is None:
                    reference = arm["needs"]
                ensure(reference == arm["needs"], "underlying needs changed between arms")
                pair[agent] = arm
            matrix[limit].append(pair)
        if progress:
            progress(i, len(seeds))
    return matrix, digest(hashes)


def _deltas(rows, key):
    return [r["reserve"]["totals"][key] - r["shared"]["totals"][key] for r in rows]


def _wins(deltas, key):
    """Beneficial changes are positive except for residual errors."""
    direction = -1 if key == "errors_left" else 1
    return {
        "wins": sum(n * direction > 0 for n in deltas),
        "ties": sum(n == 0 for n in deltas),
        "losses": sum(n * direction < 0 for n in deltas),
    }


def _interval(values):
    return {
        "delta": sum(values),
        "mean_per_opening": round(sum(values) / len(values), 6),
        "ci95": original._interval(values),
    }


def _outcome(rows, key):
    denominator = METRICS[key]
    deltas = _deltas(rows, key)
    paths = []
    groups = []
    for index, (priority, withdraw) in enumerate(BRANCHES):
        values = []
        totals = Counter()
        for row in rows:
            a, b = (row[agent]["paths"][index] for agent in AGENTS)
            ensure(a[denominator] == b[denominator], "mismatched path denominator")
            totals.update(shared=a[key], reserve=b[key], denominator=a[denominator])
            values.append(b[key] - a[key])
        groups.append(
            {
                "priority": priority,
                "withdraw": withdraw,
                **totals,
                "delta": sum(values),
                **_wins(values, key),
            }
        )
        paths.extend(values)
    ensure(sum(deltas) == sum(paths), "opening and branch effects disagree")
    return {
        "denominator": sum(g["denominator"] for g in groups),
        "shared": sum(g["shared"] for g in groups),
        "reserve": sum(g["reserve"] for g in groups),
        **_interval(deltas),
        "openings": _wins(deltas, key),
        "paths": _wins(paths, key),
        "by_branch": groups,
    }


def _cost(delta):
    additional = delta["resolved"]
    return round(delta["errors_left"] / additional, 6) if additional > 0 else None


def _joint(vectors):
    """Supplementary Pareto descriptions, with no weights or tie-breaking score."""
    counts = dict.fromkeys(("reserve_dominates", "shared_dominates", "tie", "tradeoff"), 0)
    for vector in vectors:
        signed = [v if k != "errors_left" else -v for k, v in vector.items()]
        if not any(signed):
            label = "tie"
        elif min(signed) >= 0:
            label = "reserve_dominates"
        elif max(signed) <= 0:
            label = "shared_dominates"
        else:
            label = "tradeoff"
        counts[label] += 1
    return counts


def _influence(seeds, vectors, *, primary):
    """Recompute the contrasts after omitting each complete opening, with all its paths."""
    ensure(len(vectors) == len(seeds) >= 2, "need at least two matched openings")
    total = {k: sum(v[k] for v in vectors) for k in METRICS}
    contributions = [v["resolved"] for v in vectors]
    greatest = max(contributions)
    top_seed = min(s for s, v in zip(seeds, contributions, strict=True) if v == greatest)
    influential = None
    rows = []
    intervals = []
    for i, (seed, vector) in enumerate(zip(seeds, vectors, strict=True)):
        delta = {k: total[k] - vector[k] for k in METRICS}
        mean = round(delta["resolved"] / (len(seeds) - 1), 6)
        row = [seed, *delta.values(), mean, _cost(delta)]
        largest = greatest > 0 and seed == top_seed
        if largest or primary:
            bounds = original._interval(contributions[:i] + contributions[i + 1 :])
            if primary:
                row.append(bounds)
                intervals.append(bounds)
            if largest:
                influential = {
                    "seed": seed,
                    "contribution": greatest,
                    "fraction_of_net": round(greatest / total["resolved"], 6)
                    if total["resolved"] > 0
                    else None,
                    "remaining_delta": delta,
                    "mean_per_opening": mean,
                    "ci95": bounds,
                    "errors_per_recovery": _cost(delta),
                }
        rows.append(row)

    columns = [*OMITTED]
    if primary:
        columns.append("resolved_ci95")
    ranges = {}
    for name in OMITTED[1:]:
        values = [row[columns.index(name)] for row in rows if row[columns.index(name)] is not None]
        ranges[name] = [min(values), max(values)] if values else None
    summary = {
        "columns": columns,
        "ranges": ranges,
        "positive_totals": sum(total["resolved"] - n > 0 for n in contributions),
        "rows": rows,
    }
    if primary:
        summary["positive_lower_bounds"] = sum(x is not None and x[0] > 0 for x in intervals)
        summary["unavailable_intervals"] = intervals.count(None)
    return influential, summary


def _opening_row(pair):
    def compact(agent):
        arm = pair[agent]
        return [*(arm["totals"][k] for k in COLUMNS[:-1]), arm["run_sha256"]]

    return {
        "seed": pair["seed"],
        "needs": sum(pair["shared"]["needs"]),
        **{a: compact(a) for a in AGENTS},
    }


def _panel(limit, rows, reference):
    seeds = [row["seed"] for row in rows]
    ensure(seeds == [r["seed"] for r in reference], "unmatched limit comparison")
    outcomes = {k: _outcome(rows, k) for k in METRICS}
    vectors = [
        {k: r["reserve"]["totals"][k] - r["shared"]["totals"][k] for k in METRICS} for r in rows
    ]
    top, omissions = _influence(seeds, vectors, primary=limit == PRIMARY)
    needs = sum(sum(r["shared"]["needs"]) for r in rows)
    ensure(
        needs * len(BRANCHES) == outcomes["resolved"]["denominator"], "needs differ across paths"
    )
    cell = {
        "weekly_limit": limit,
        "underlying_needs": needs,
        "outcomes": outcomes,
        "errors_per_recovery": _cost({k: v["delta"] for k, v in outcomes.items()}),
        "operations": {
            agent: {k: sum(r[agent]["totals"][k] for r in rows) for k in SPENDING}
            for agent in AGENTS
        },
        "largest_positive_removed": top,
        "leave_one_out": omissions,
        "supplementary_pareto_openings": _joint(vectors),
        "openings": [_opening_row(r) for r in rows],
    }
    if limit == PRIMARY:
        score = outcomes["resolved"]
        paired = score["openings"]
        cell["proactive_checks"] = {
            "positive_net": score["delta"] > 0,
            "positive_lower_bound": score["ci95"][0] > 0 if score["ci95"] is not None else None,
            "positive_after_any_omission": omissions["positive_totals"] == len(seeds),
            "more_opening_wins_than_losses": paired["wins"] > paired["losses"],
        }
    else:
        cell["contrast_minus_four"] = {
            k: _interval(
                [x - y for x, y in zip(_deltas(rows, k), _deltas(reference, k), strict=True)]
            )
            for k in ("resolved", "errors_left")
        }
    return cell


def study(seeds=SEEDS, progress=None):
    """Freeze the public CLI to the new seeds. Smaller independent panels support tests."""
    seeds = list(seeds)
    ensure(
        len(seeds) >= 2
        and all(type(s) is int and s >= 0 for s in seeds)
        and len(set(seeds)) == len(seeds)
        and set(seeds).isdisjoint(original.SEEDS),
        "use distinct openings outside the previous study",
    )
    seeds.sort()
    plan = (HOME / "RENEWAL.md").read_text(encoding="utf8")
    matrix, opening_hash = _collect(seeds, progress)
    report = {
        "protocol": journey.VERSION,
        "plan_sha256": sha256(plan.encode("utf8")).hexdigest(),
        "openings_sha256": opening_hash,
        "seeds": seeds,
        "guard": True,
        "sampled": False,
        "primary_weekly_limit": PRIMARY,
        "contrast": "reserve_minus_shared",
        "resampling": {"unit": "opening", "draws": original.DRAWS, "seed": original.RESAMPLE_SEED},
        "run_columns": list(COLUMNS),
        "panels": [_panel(limit, matrix[limit], matrix[PRIMARY]) for limit in LIMITS],
    }
    return {**report, "sha256": digest(report)}


def verify(path=ARCHIVE, progress=None):
    """Rebuild from the registered design only. Never read settings from the supplied file."""
    saved = read_json(path)
    ensure(
        type(saved) is dict
        and saved.get("sha256") == digest({k: v for k, v in saved.items() if k != "sha256"}),
        "changed robustness file",
    )
    rebuilt = study(progress=progress)
    ensure(
        digest(rebuilt) == digest(saved),
        "journey openings, effects or recorded fingerprints differ",
    )
    return rebuilt


def _show(result):
    print(
        "Limit   Shared   Reserve  Net recovery  Errors added   Errors/recovery   Mean 95% interval"
    )
    for cell in result["panels"]:
        score = cell["outcomes"]["resolved"]
        errors = cell["outcomes"]["errors_left"]["delta"]
        cost = cell["errors_per_recovery"]
        ratio = f"{cost:.3f}" if cost is not None else "n/a"
        print(
            f"{cell['weekly_limit']:>5} {score['shared']:>8} {score['reserve']:>9}"
            f"{score['delta']:>14} {errors:>13} {ratio:>17}   {score['ci95']}"
        )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    output = cli.add_mutually_exclusive_group(required=True)
    output.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="FILE")
    output.add_argument("--out", type=Path, help="write the new-opening study to a fresh path")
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
            print("Verified all paired openings, weekly ledgers and omission analyses.")
        _show(result)
    except (ValueError, OSError, TypeError, KeyError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
