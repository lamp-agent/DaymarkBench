"""Exploratory checks of concentration and donor information. See CHECKS.md."""

from argparse import ArgumentParser
from fractions import Fraction
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import source, study

RESULTS = Path(__file__).with_name("checks.json")
FAMILIES = ("Claude", "GPT-5.6", "GPT-OSS", "Gemini", "Qwen")


def family(name):
    return next(f for f in FAMILIES if name.startswith(f))


def _rate(row, donors, field):
    counts = [row["models"][m] for m in donors]
    denom = 5 * len(counts) if field == "act" else sum(m["observed"] for m in counts)
    ensure(denom > 0, "no trials for donor set")
    return Fraction(sum(m[field] for m in counts), denom)


def donor_picks(rows, target, names):
    """Expected inclusion vectors. Average the single-donor yields, not their scores."""
    others = sorted(set(names) - {target})
    complete = [m for m in others if all(s["models"][m]["observed"] == 5 for s in rows)]
    outside = [m for m in others if family(m) != family(target)]
    ensure(complete and outside, "no complete or cross-family donors")

    def picks(donors, field):
        scores = [_rate(row, donors, field) for row in rows]
        return study.inclusion(scores, study.BUDGET)

    result = {
        "peer_judgments": picks(others, "act"),
        "outside_family": picks(outside, "equivalent"),
    }
    for field in ("act", "equivalent"):
        result["complete_" + field] = picks(complete, field)
        separate = [picks([donor], field) for donor in complete]
        result["single_" + field] = [
            sum(column) / len(complete) for column in zip(*separate, strict=True)
        ]
    return result


def _placements(rows, name):
    return {k: study.inclusion(v, study.BUDGET) for k, v in study.priorities(rows, name).items()}


def _yield_by_context(rows, name, picks, outcome):
    return [
        p
        * s["models"][name]["equivalent"]
        * (s["dissent"] if outcome == "votes" else int(s["dissent"] >= 2))
        for p, s in zip(picks, rows, strict=True)
    ]


def _sum_yields(rows, placement, outcome):
    return {
        k: sum(
            sum(_yield_by_context(rows, name, methods[k], outcome))
            for name, methods in placement.items()
        )
        for k in next(iter(placement.values()))
    }


def _removals(rows, names):
    """Delete the same contexts across all models, reallocate all five slots per target."""
    groups = {}
    for row in rows:
        groups.setdefault(row["id"].rsplit("_", 1)[0], []).append(row["id"])
    ensure(
        len(groups) == 15 and sorted(map(len, groups.values())) == [1] + [2] * 14,
        "wrong context groups",
    )
    analyses = {k: {} for k in ("votes", "majority")}
    for unit, subsets in (
        ("scenario", [[r["id"]] for r in rows]),
        ("pair_id", list(groups.values())),
    ):
        for groups_by_unit in analyses.values():
            groups_by_unit[unit] = []
        for omit in subsets:
            keep = [r for r in rows if r["id"] not in omit]
            placements = {m: _placements(keep, m) for m in names}
            for outcome in analyses:
                scores = _sum_yields(keep, placements, outcome)
                entry = {
                    key: scores[left] - scores[right]
                    for key, (left, right) in study.CONTRASTS.items()
                }
                analyses[outcome][unit].append({"omit": omit, **entry})
    return analyses


def checks(data):
    source.validate(data)
    rows = data["scenarios"]
    names = sorted(rows[0]["models"])
    base = {m: _placements(rows, m) for m in names}
    distinct = {k: len({tuple(base[m][k]) for m in names}) for k in base[names[0]]}
    placement = {m: {**base[m], **donor_picks(rows, m, names)} for m in names}
    removals = _removals(rows, names)
    targets = {}
    for outcome in removals:
        yields = _sum_yields(rows, placement, outcome)
        contributions = [_yield_by_context(rows, m, base[m]["peers"], outcome) for m in names]
        selected = [
            {"id": r["id"], "dissent": r["dissent"], "yield": sum(column)}
            for i, (r, column) in enumerate(
                zip(rows, zip(*contributions, strict=True), strict=True)
            )
            if any(base[m]["peers"][i] for m in names)
        ]
        ensure(sum(x["yield"] for x in selected) == yields["peers"], "decomposition failed")
        targets[outcome] = {"yields": yields, "selected": selected, "removals": removals[outcome]}
    return study._numbers(
        {
            "protocol": "review-checks-v1",
            "source": data["source"],
            "counts_sha256": digest(data),
            "budget": study.BUDGET,
            "distinct_inclusion_vectors": distinct,
            "targets": targets,
        }
    )


def main(argv=None):
    cli = ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--verify", type=Path, nargs="?", const=RESULTS, metavar="FILE")
    args = cli.parse_args(argv)
    try:
        data = checks(read_json(source.COUNTS))
        if args.verify:
            ensure(digest(data) == digest(read_json(args.verify)), "review checks differ")
            print("Verified donor controls, scenario contributions and deletion checks.")
        else:
            write_new(args.out, data)
        print(data["distinct_inclusion_vectors"])
        for outcome, entry in data["targets"].items():
            print(outcome, entry["yields"])
            for unit, runs in entry["removals"].items():
                for contrast in study.CONTRASTS:
                    values = [r[contrast] for r in runs]
                    print(
                        unit,
                        contrast,
                        min(values),
                        max(values),
                        sum(v > 0 for v in values),
                        "positive",
                    )
    except (ValueError, KeyError, TypeError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
