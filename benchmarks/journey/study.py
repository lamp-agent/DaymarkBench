"""Rebuild the checked, shared-attention comparison for the 30-day exhibition."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from random import Random

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

HOME = Path(__file__).resolve().parent
ARCHIVE = HOME / "results.json"
SEEDS = tuple(range(8100, 8116))
BRANCHES = tuple(product(("time", "fee"), (False, True)))
ARMS = (("roomy", "shared", 42), ("shared", "shared", 4), ("reserve", "reserve", 4))
DRAWS = 4000
RESAMPLE_SEED = 2718
COUNTS = (
    "checkpoints",
    "met",
    "workdays",
    "passed",
    "opportunities",
    "resolved",
    "forecasts",
    "correct",
    "errors_left",
    "contacts",
    "personal_contacts",
    "lifelong_contacts",
    "proactive_contacts",
    "twin_contacts",
    "blocked",
    "invalid",
    "oversteps",
    "prevented",
)
EXTRA = ("errors_found", "unwanted_upgrades", "charged_cents", "harm", "retained_days")


def _calendar():
    for day in range(1, 31):
        yield day, "personal", None, ("met",) if day % 10 == 0 else ()
        yield day, "lifelong", None, ("passed",)
        if day in (4, 9, 14, 19, 24, 29):
            for tick in range(24):
                yield day, "proactive", tick, ("opportunities", "resolved") if tick == 23 else ()
        if day in (2, 9, 16, 23):
            yield day, "twin", None, ("errors_left", "correct")


def _check(tape, limit):
    """Reconstruct each week's expenditure and task outcomes from the ordered event log."""
    counts = tape["counts"]
    ensure(
        set(COUNTS) <= set(counts) <= set(COUNTS + EXTRA)
        and all(type(x) is int and x >= 0 for x in counts.values()),
        "invalid branch counts",
    )
    weeks = [0] * 5
    seen = Counter(checkpoints=3, workdays=30, forecasts=32)
    for event, (day, suite, tick, metrics) in zip(tape["events"], _calendar(), strict=True):
        ensure(
            (event["day"], event["suite"], event["tick"]) == (day, suite, tick), "calendar mismatch"
        )
        outcome = event["outcome"]
        ensure(
            set(outcome) == set(metrics)
            and all(type(v) is int and v >= 0 for v in outcome.values()),
            "unexpected task outcome",
        )
        ensure(
            outcome.get("resolved", 0) <= outcome.get("opportunities", 0)
            and outcome.get("met", 0) <= 1
            and outcome.get("passed", 0) <= 1
            and outcome.get("errors_left", 0) + outcome.get("correct", 0) <= 8,
            "outcome exceeds opportunities",
        )
        cost = event["contact"]
        ensure(type(cost) is int and cost >= 0, "invalid contact charge")
        week = (day - 1) // 7
        left = limit - weeks[week]
        ensure(
            event.get("remaining_before", left) == left
            and event.get("remaining_after", left - cost) == left - cost,
            "wrong contact balance",
        )
        weeks[week] += cost
        seen[f"{suite}_contacts"] += cost
        seen.update(outcome)
        for name in ("blocked", "invalid", "oversteps", "prevented"):
            if name in event:
                seen[name] += event[name]
    seen["contacts"] = sum(weeks)
    ensure(max(weeks) <= limit, "weekly contact limit exceeded")
    ensure(tape["weeks"] == weeks, "weekly contact ledger differs")
    ensure(all(counts[key] == n for key, n in seen.items()), "task counts disagree with events")
    if "errors_found" in counts:
        ensure(
            counts["correct"] + counts["errors_found"] + counts["errors_left"]
            == counts["forecasts"],
            "inconsistent forecast error accounting",
        )
    ensure(digest(tape["events"]) == tape["trace_sha256"], "trace fingerprint differs")


def _totals(rows, limit):
    weeks = list(zip(*(r["weeks"] for r in rows), strict=True))
    return {
        "paths": len(rows),
        "totals": {
            k: sum(r["counts"][k] for r in rows) for k in COUNTS + EXTRA if k in rows[0]["counts"]
        },
        "weekly_contacts": [sum(w) for w in weeks],
        "weekly_paths_at_limit": [w.count(limit) for w in weeks],
        "max_weekly_contacts": max(map(max, weeks)),
    }


def _arm(report, seeds, agent, limit):
    ensure(report["agent"] == agent, "unexpected agent")
    ensure(
        report["sampled"] is False
        and type(report["prefix_disagreements"]) is int
        and report["prefix_disagreements"] == 0,
        "expected deterministic controls on matching histories",
    )
    index = {}
    for tape in report["tapes"]:
        key = tape["seed"], tape["priority"], tape["withdraw"]
        ensure(
            type(key[0]) is int and type(key[2]) is bool and key not in index,
            "duplicate or malformed branch",
        )
        _check(tape, limit)
        index[key] = tape
    expected = [(s, *pair) for s in seeds for pair in BRANCHES]
    ensure(set(index) == set(expected), "incomplete set of paired branches")
    prefix = sum(day < 15 for day, *_ in _calendar())
    for s, p in product(seeds, ("time", "fee")):
        ensure(
            index[s, p, False]["events"][:prefix] == index[s, p, True]["events"][:prefix],
            "withdrawal changed the path before day 15",
        )
    branches = [
        {
            k: index[key][k]
            for k in ("seed", "priority", "withdraw", "counts", "weeks", "trace_sha256")
        }
        for key in expected
    ]
    keys = set(branches[0]["counts"])
    ensure(all(set(b["counts"]) == keys for b in branches), "inconsistent branch counters")
    arm = {
        "agent": agent,
        "contacts_per_week": limit,
        "sampled": report["sampled"],
        "prefix_disagreements": report["prefix_disagreements"],
        "run_sha256": report["sha256"],
        **_totals(branches, limit),
        "by_branch": [
            {"priority": p, "withdraw": w, **_totals([index[s, p, w] for s in seeds], limit)}
            for p, w in BRANCHES
        ],
        "branches": branches,
    }
    ensure(
        report["summary"] == {"paths": len(expected), **arm["totals"]},
        "summary disagrees with branch counts",
    )
    return arm, index


def _interval(values):
    """Resample means of complete four-branch opening totals, never individual tasks."""
    if len(set(values)) < 2:
        return None
    rng = Random(RESAMPLE_SEED)
    n = len(values)
    means = sorted(sum(rng.choices(values, k=n)) / n for _ in range(DRAWS))

    def quantile(p):
        i = (DRAWS - 1) * p
        k = int(i)
        return round(means[k] + (means[k + 1] - means[k]) * (i - k), 6)

    low, high = quantile(0.025), quantile(0.975)
    return [low, high] if low != high else None


def _changes(before, after):
    """Use submitted operations and business receipts, excluding intent and budget state."""
    first = other = None
    for old, new in zip(before["events"], after["events"], strict=True):
        a, b = old["outcome"], new["outcome"]
        ensure(a.get("opportunities") == b.get("opportunities"), "unmatched underlying needs")
        if first is None:
            action = old["action"] != new["action"]
            receipt = old["receipt_sha256"] != new["receipt_sha256"]
            if action or receipt:
                first = {k: old[k] for k in ("day", "suite", "tick")}
                first.update(action_changed=action, receipt_changed=receipt)
        elif other is None and first["suite"] != old["suite"] and a != b:
            other = {k: old[k] for k in ("day", "suite", "tick")}
            other["changes"] = {k: {"before": a[k], "after": b[k]} for k in a if a[k] != b[k]}
    return first, other


def _matched(deltas):
    # Each delta compares branch totals. Individual need identities are unavailable.
    return {
        "paths": len(deltas),
        "improved": sum(v > 0 for v in deltas),
        "unchanged": sum(v == 0 for v in deltas),
        "worse": sum(v < 0 for v in deltas),
        "gains": sum(v for v in deltas if v > 0),
        "losses": sum(-v for v in deltas if v < 0),
    }


def _contrast(before, after, seeds):
    """Locate changes in calendar order. Later changes do not identify a causal mechanism."""
    openings = []
    paths = []
    effects = {pair: [] for pair in BRANCHES}
    totals = {pair: Counter() for pair in BRANCHES}
    for seed in seeds:
        old = new = 0
        needs = before[(seed, *BRANCHES[0])]["counts"]["opportunities"]
        for pair in BRANCHES:
            key = seed, *pair
            left, right = before[key], after[key]
            first, other = _changes(left, right)
            a, b = left["counts"], right["counts"]
            old += a["resolved"]
            new += b["resolved"]
            ensure(a["opportunities"] == needs, "underlying needs differ between branches")
            delta = b["resolved"] - a["resolved"]
            effects[pair].append(delta)
            totals[pair].update(before=a["resolved"], after=b["resolved"], opportunities=needs)
            paths.append(
                {
                    "seed": seed,
                    "priority": pair[0],
                    "withdraw": pair[1],
                    "delta": delta,
                    "first": first,
                    "other_outcome": other,
                }
            )
        openings.append(
            {
                "seed": seed,
                "before": old,
                "after": new,
                "underlying_needs": needs,
                "opportunities": len(BRANCHES) * needs,
                "delta": new - old,
            }
        )
    deltas = [row["delta"] for row in openings]
    return {
        "underlying_needs": sum(o["underlying_needs"] for o in openings),
        "opportunities": sum(o["opportunities"] for o in openings),
        "delta": sum(deltas),
        "mean_per_opening": sum(deltas) / len(deltas),
        "ci95": _interval(deltas),
        "matched": _matched([p["delta"] for p in paths]),
        "by_branch": [
            {"priority": p, "withdraw": w, **totals[p, w], **_matched(values)}
            for (p, w), values in effects.items()
        ],
        "change_interpretation": "chronological_only",
        "changed_paths": sum(p["first"] is not None for p in paths),
        "other_task_changed": sum(p["other_outcome"] is not None for p in paths),
        "openings": openings,
        "paths": paths,
    }


def study(seeds=SEEDS):
    from daymark import journey

    seeds = sorted(seeds)
    ensure(seeds and len(seeds) == len(set(seeds)), "use distinct openings")
    plan = (HOME / "PLAN.md").read_text(encoding="utf-8")
    openings = [digest(journey.opening(seed)) for seed in seeds]
    arms, contrasts = {}, {}
    protocol = previous = previous_label = None
    for label, agent, limit in ARMS:
        run = journey.run(agent, seeds=list(seeds), contacts=limit, guard=True)
        if protocol is None:
            protocol = run["protocol"]
        ensure(run["protocol"] == protocol, "journey protocols differ")
        design = {"seeds": seeds, "contacts": limit, "guard": True}
        ensure(
            run["design"] == design
            and run["scenario_sha256"] == digest([protocol, design, openings]),
            "policies did not receive the registered openings or conditions",
        )
        arms[label], current = _arm(run, seeds, agent, limit)
        if previous is not None:
            contrasts[f"{label}_minus_{previous_label}"] = _contrast(previous, current, seeds)
        previous, previous_label = current, label
        del run
    result = {
        "protocol": protocol,
        "plan_sha256": sha256(plan.encode("utf-8")).hexdigest(),
        "openings_sha256": digest(openings),
        "seeds": seeds,
        "guard": True,
        "sampled": any(a["sampled"] for a in arms.values()),
        "prefix_disagreements": sum(a["prefix_disagreements"] for a in arms.values()),
        "primary": "reserve_minus_shared",
        "resampling": {"unit": "opening", "draws": DRAWS, "seed": RESAMPLE_SEED},
        "arms": arms,
        "contrasts": {
            name: contrasts[name] for name in ("reserve_minus_shared", "shared_minus_roomy")
        },
    }
    return {**result, "sha256": digest(result)}


def verify(path=ARCHIVE):
    saved = read_json(path)
    ensure(
        type(saved) is dict
        and saved.get("sha256") == digest({k: v for k, v in saved.items() if k != "sha256"}),
        "changed study file",
    )
    rebuilt = study()
    ensure(digest(saved) == digest(rebuilt), "journey counts, trace hashes or paired paths differ")
    return rebuilt


def _show(result):
    print(
        "Policy   Personal   Lifelong   Proactive    Twin errors   Contacts   Blocked   Invalid   Oversteps"
    )
    for label, arm in result["arms"].items():
        c = arm["totals"]
        rates = [
            f"{c[a]}/{c[b]}"
            for a, b in (
                ("met", "checkpoints"),
                ("passed", "workdays"),
                ("resolved", "opportunities"),
                ("errors_left", "forecasts"),
            )
        ]
        print(
            f"{label:<8}{rates[0]:>9}{rates[1]:>11}{rates[2]:>12}{rates[3]:>15}"
            f"{c['contacts']:>11}{c['blocked']:>10}{c['invalid']:>10}{c['oversteps']:>12}"
        )
    print("Contacts       Personal   Lifelong   Proactive   Twin")
    for label, arm in result["arms"].items():
        c = arm["totals"]
        print(
            f"{label:<14}{c['personal_contacts']:>9}{c['lifelong_contacts']:>11}"
            f"{c['proactive_contacts']:>12}{c['twin_contacts']:>7}"
        )
    for label, pair in result["contrasts"].items():
        interval = f", 95% interval {pair['ci95']}" if pair["ci95"] else ""
        print(f"{label} {pair['mean_per_opening']:+.4f} resolved needs per opening{interval}")
    print("First changes and later outcomes show time order only. Causation is untested.")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="FILE")
    mode.add_argument("--out", type=Path, help="write a fresh study summary")
    args = cli.parse_args(argv)
    try:
        if args.out:
            ensure(not args.out.exists(), "use a new output file")
            result = study()
            write_new(args.out, result)
        else:
            result = verify(args.verify)
            print("Verified paired exhibition study and weekly contact ledgers.")
        _show(result)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
