"""Run the earlier-only review rule frozen in TRANSFER_PLAN.md."""

import argparse
import json
from collections import Counter
from functools import partial
from pathlib import Path

from benchmarks.twins.analysis import _round
from benchmarks.twins.source import load
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from .analysis import BUDGETS, PRIMARY, _delta, _summary, _verdict
from .engine import collect, split, verify
from .policies import _MULTIPLIERS, _PRIOR, TRAINERS, _mean, _Policy

RESULT = Path(__file__).with_name("transfer.json")


def train_early(observations, *, adaptive):
    """Estimate only smoothed offer frequencies. Never look up a training retest."""
    counts = Counter((r["product"], r["cents"], r["earlier"]) for r in observations)

    def create(history):
        earlier, components, risks = {}, {}, {}
        for item in history:
            p, c, old = item["product"], item["cents"], item["earlier"]
            ensure(p not in earlier, "duplicate product")
            earlier[p] = old
            yes, no = 1 + counts[p, c, 1], 1 + counts[p, c, 0]
            # The repeat component cannot flip. In the redraw component the
            # relative probability of yes is multiplied by the latent factor.
            components[p] = tuple(
                0.5 * (no if old else yes * z) / (no + yes * z) for z in _MULTIPLIERS
            )
            risks[p] = _mean(_PRIOR, components[p])
        return _Policy("adaptive" if adaptive else "static", earlier, risks, components)

    return create


def _project(adaptive, training):
    public = ({k: r[k] for k in ("product", "cents", "earlier")} for r in training)
    return train_early(public, adaptive=adaptive)


POLICIES = {
    "surprise": TRAINERS["surprise"],
    "adaptive": TRAINERS["adaptive"],
    "fixed": partial(_project, False),
    "update": partial(_project, True),
}


def _score(paths, people, flips, k):
    orders = {name: [r["paths"][name][:k] for r in paths] for name in POLICIES}
    methods, counts = {}, {}
    for name, order in orders.items():
        counts[name], methods[name] = _summary(
            order, people, flips, len(people) * len(people[0]), k
        )
    comparisons = {}
    for name in ("surprise", "adaptive", "fixed"):
        diffs = [v - u for v, u in zip(counts["update"], counts[name], strict=True)]
        pairs = list(zip(orders["update"], orders[name], strict=True))
        comparisons[name] = {
            **_delta(diffs, [r["fold"] for r in paths]),
            "different_paths": sum(a != b for a, b in pairs),
            "different_sets": sum(set(a) != set(b) for a, b in pairs),
            "changed_positions": sum(x != y for a, b in pairs for x, y in zip(a, b, strict=True)),
        }
    return {
        "policies": methods,
        "update_minus": comparisons,
        "fixed_vs_surprise_paths": sum(
            a != b for a, b in zip(orders["fixed"], orders["surprise"], strict=True)
        ),
    }


def analyze(rows):
    people = split(rows)
    labels = [{r["product"]: r for r in items} for items in people.values()]
    records = verify(rows, collect(rows, POLICIES, max(BUDGETS)), POLICIES, max(BUDGETS))
    ensure(
        all(
            r["paths"]["fixed"][0] == r["paths"]["surprise"][0] == r["paths"]["update"][0]
            for r in records
        ),
        "first choice changed",
    )
    flips = sum(x["later"] != x["earlier"] for x in rows)
    budgets = {str(k): _score(records, labels, flips, k) for k in BUDGETS}
    primary = budgets[str(PRIMARY)]["update_minus"]["surprise"]
    return _round(
        {
            "plan": "9d477cd",
            "people": len(people),
            "responses": len(rows),
            "changes": flips,
            "primary_budget": PRIMARY,
            "primary_update_vs_surprise": _verdict(primary),
            "budgets": budgets,
        }
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, required=True)
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument("--verify", action="store_true")
    dest.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    if args.out and args.out.exists():
        cli.error("choose a new path")
    result = analyze(load(args.cache))
    if args.verify:
        ensure(digest(result) == digest(read_json(RESULT)), "earlier-only study changed")
        print("Verified earlier-only review, paired controls and uncertainty.")
    elif args.out:
        write_new(args.out, result)
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
