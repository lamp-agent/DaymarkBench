"""Budgeted review of a held-out endpoint's matching calls against a reference panel."""

from argparse import ArgumentParser
from fractions import Fraction
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import source

RESULTS = Path(__file__).with_name("results.json")
CONTRASTS = {"primary": ("peers", "self"), "secondary": ("votes_peers", "votes")}
METHODS = ("uniform", "self", "peers", "votes", "votes_self", "votes_peers", "hindsight")
BUDGET = 5


def priorities(rows, target):
    """No target executions or trial counts enter the six prospective rankings."""
    scores = {name: [] for name in METHODS[:-1]}
    for scenario in rows:
        panel = scenario["models"]
        dissent = scenario["dissent"]
        own = panel[target]["act"]
        others = [v for model, v in panel.items() if model != target]
        observed = sum(x["observed"] for x in others)
        ensure(observed > 0, "no donor trials")
        peers = Fraction(sum(x["equivalent"] for x in others), observed)
        scores["uniform"].append(0)
        scores["self"].append(own)
        scores["peers"].append(peers)
        scores["votes"].append(dissent)
        scores["votes_self"].append(dissent * own)
        scores["votes_peers"].append(dissent * peers)
    return scores


def inclusion(scores, budget):
    """Expected inclusion under uniform sampling within the boundary tie."""
    ensure(type(budget) is int and 0 <= budget <= len(scores), "budget outside panel")
    if budget == 0:
        return [Fraction()] * len(scores)
    edge = sorted(scores, reverse=True)[budget - 1]
    share = Fraction(budget - sum(v > edge for v in scores), scores.count(edge))
    return [share if v == edge else Fraction(int(v > edge)) for v in scores]


def bounds(weights, observed, missing):
    """Use one completion of the missing outcomes for both sides of the contrast."""
    actual = sum(w * y for w, y in zip(weights, observed, strict=True))
    changes = [w * u for w, u in zip(weights, missing, strict=True)]
    return [
        actual + sum(min(c, 0) for c in changes),
        actual,
        actual + sum(max(c, 0) for c in changes),
    ]


def _empty(total, missing):
    return {
        "total": total,
        "missing": missing,
        "yields": {name: [] for name in METHODS},
        "contrasts": {key: [] for key in CONTRASTS},
    }


def curve(rows, target, outcome):
    ensure(outcome in ("votes", "majority"), "unknown target")
    scores = priorities(rows, target)
    weight = [s["dissent"] if outcome == "votes" else int(s["dissent"] >= 2) for s in rows]
    series = [s["models"][target] for s in rows]
    observed = [v["equivalent"] * w for v, w in zip(series, weight, strict=True)]
    missing = [(5 - v["observed"]) * w for v, w in zip(series, weight, strict=True)]
    scores["hindsight"] = observed
    data = _empty(sum(observed), sum(5 - v["observed"] for v in series))
    for budget in range(len(rows) + 1):
        picks = {name: inclusion(s, budget) for name, s in scores.items()}
        for name, probs in picks.items():
            value = sum(p * y for p, y in zip(probs, observed, strict=True))
            data["yields"][name].append(value)
        for key, (a, b) in CONTRASTS.items():
            delta = [p - q for p, q in zip(picks[a], picks[b], strict=True)]
            interval = bounds(delta, observed, missing)
            ensure(interval[1] == data["yields"][a][-1] - data["yields"][b][-1], "bad contrast")
            data["contrasts"][key].append(interval)
    return data


def _aggregate(curves):
    total = _empty(sum(c["total"] for c in curves), sum(c["missing"] for c in curves))
    for name in METHODS:
        total["yields"][name] = [
            sum(y) for y in zip(*(c["yields"][name] for c in curves), strict=True)
        ]
    for key in CONTRASTS:
        total["contrasts"][key] = [
            [sum(x) for x in zip(*triples, strict=True)]
            for triples in zip(*(c["contrasts"][key] for c in curves), strict=True)
        ]
    return total


def _numbers(x):
    # Only the last serialization step rounds. Keep tiny differences out of sign tests.
    if isinstance(x, Fraction):
        return int(x) if x.denominator == 1 else round(float(x), 8)
    if isinstance(x, dict):
        return {k: _numbers(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_numbers(v) for v in x]
    return x


def study(data):
    source.validate(data)
    rows = data["scenarios"]
    names = sorted(rows[0]["models"])
    targets = {}
    for outcome in ("votes", "majority"):
        by_model = {m: curve(rows, m, outcome) for m in names}
        total = _aggregate(list(by_model.values()))
        comparisons = {}
        for key in CONTRASTS:
            diffs = [x["contrasts"][key][BUDGET][1] for x in by_model.values()]
            comparisons[key] = {
                "wins": sum(x > 0 for x in diffs),
                "ties": diffs.count(0),
                "losses": sum(x < 0 for x in diffs),
                "positive_sum": sum(diffs) > 0,
                "consistent": all(x > 0 for x in diffs),
            }
        targets[outcome] = {"all": total, "models": by_model, "at_five": comparisons}
    return _numbers(
        {
            "protocol": "review-budget-v1",
            "source": data["source"],
            "counts_sha256": digest(data),
            "budget": BUDGET,
            "scenarios": len(rows),
            "judgments": len(rows) * len(names) * 5,
            "invalid": sum(m["invalid"] for r in rows for m in r["models"].values()),
            "matches": sum(m["equivalent"] for r in rows for m in r["models"].values()),
            "targets": targets,
        }
    )


def main(argv=None):
    cli = ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--verify", type=Path, nargs="?", const=RESULTS, metavar="FILE")
    cli.add_argument("--counts", type=Path, default=source.COUNTS)
    args = cli.parse_args(argv)
    try:
        data = study(read_json(args.counts))
        if args.verify:
            ensure(digest(read_json(args.verify)) == digest(data), "review results differ")
            print("Verified both targets, seven rankings and all 30 review budgets.")
        else:
            write_new(args.out, data)
        for name, res in data["targets"].items():
            print(
                name,
                "at",
                BUDGET,
                "per model",
                res["all"]["contrasts"]["primary"][BUDGET],
                res["at_five"]["primary"],
            )
    except (OSError, TypeError, KeyError, ValueError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
