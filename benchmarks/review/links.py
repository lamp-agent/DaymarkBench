"""Identify the possible same-rater advantage from unlinked three-vote histograms."""

from argparse import ArgumentParser
from functools import cache
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import manifest, source, transfer

RESULTS = Path(__file__).with_name("links.json")


def histograms(folder):
    """Use the same hash-checked votes as the transfer panel, keeping four categories."""
    source._votes(folder)
    return {
        sid: list(map(int, fields[:4]))
        for sid, *fields in source._rows(folder, source._PANEL)
        if sid in manifest._PAIRS
    }


@cache
def _totals(left, right):
    # Recurse on remaining category counts only. Keep no identity information.
    if not any(left):
        return frozenset({0})
    i = next(k for k, v in enumerate(left) if v)
    rest = left[:i] + (left[i] - 1,) + left[i + 1 :]
    possible = set()
    for j, v in enumerate(right):
        if v:
            after = right[:j] + (v - 1,) + right[j + 1 :]
            possible.update(int(i == j) + m for m in _totals(rest, after))
    return frozenset(possible)


def attainable(left, right):
    ensure(
        len(left) == len(right)
        and len(left) in (2, 4)
        and all(type(v) is int and v >= 0 for v in (*left, *right))
        and sum(left) == sum(right) == 3,
        "expected two histograms of three votes",
    )
    values = _totals(tuple(left), tuple(right))
    # Extremes from the unavoidable overlap and largest common mass in each class.
    lo = sum(max(0, a + b - 3) for a, b in zip(left, right, strict=True))
    hi = sum(min(a, b) for a, b in zip(left, right, strict=True))
    ensure(min(values) == lo and max(values) == hi, "bad matching bounds")
    return sorted(values)


def summarize(pairs):
    ensure(pairs, "no pairs")
    outcomes = {0}
    cross = 0
    for a, b in pairs:
        cross += sum(x * y for x, y in zip(a, b, strict=True))
        matches = attainable(a, b)
        outcomes = {u + v for u in outcomes for v in matches}
    differences = sorted(3 * m - cross for m in outcomes)
    return {
        "pairs": len(pairs),
        "destinations": 3 * len(pairs),
        "cross_matches": cross,
        "same_matches": sorted(outcomes),
        # Divide each by 2 for expected extra matches, or by 6n for a rate.
        "twice_extra_matches": differences,
        "possible_signs": [
            k
            for k, holds in (
                ("negative", differences[0] < 0),
                ("zero", 0 in differences),
                ("positive", differences[-1] > 0),
            )
            if holds
        ],
    }


def analyze(rows, counts, binary):
    links = {}
    for row in rows:
        h = counts[row["id"]]
        if binary:
            h = [h[0], sum(h[1:])]
        links.setdefault(row["pair"], {})[row["variant"]] = h
    groups = {}
    for row in rows:
        if row["variant"] == "low":
            pair = links[row["pair"]]
            a, b = pair["low"], pair["high"]
            keys = ["all", row["factor"]]
            if row["family"] in transfer.HELD_OUT:
                keys.append("reserved")
            if a == b:
                keys.append("identical_histograms")
            for key in keys:
                groups.setdefault(key, []).append((a, b))
    ensure(len(groups["all"]) == 48 and len(groups["reserved"]) == 12, "wrong pairs")
    return {key: summarize(pairs) for key, pairs in groups.items()}


def study(panel, counts):
    manifest.validate(panel)
    rows = panel["scenarios"]
    ensure(type(counts) is dict and set(counts) == {r["id"] for r in rows}, "wrong vote inventory")
    for row in rows:
        h = counts[row["id"]]
        ensure(
            type(h) is list
            and len(h) == 4
            and all(type(v) is int and v >= 0 for v in h)
            and sum(h) == 3
            and 3 - h[0] == row["dissent"],
            "vote counts differ from manifest",
        )
    return {
        "protocol": "review-unlinked-v1",
        "source": manifest.SOURCE
        + " This analysis retains four vote counts and calculates possible matching totals.",
        "panel_sha256": digest(panel),
        "vote_file_sha256": source.HASHES[source._PANEL],
        "categories": list(source._VOTES),
        "counts": counts,
        "binary": analyze(rows, counts, True),
        "four_way": analyze(rows, counts, False),
    }


def main(argv=None):
    cli = ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=RESULTS, metavar="FILE")
    mode.add_argument("--out", type=Path)
    cli.add_argument("--source", type=Path, help="reconstruct votes from the original CSV")
    args = cli.parse_args(argv)
    try:
        ensure(args.verify or args.source, "--out requires --source DIR")
        original = read_json(args.verify) if args.verify else None
        counts = histograms(args.source) if args.source else original["counts"]
        report = study(read_json(manifest.COUNTS), counts)
        if args.verify:
            ensure(digest(report) == digest(original), "anonymous vote bounds differ")
            print("Verified attainable counts from 48 disjoint pairs in both scoring systems.")
        else:
            write_new(args.out, report)
        for mode in ("binary", "four_way"):
            for group, r in report[mode].items():
                possible = r["twice_extra_matches"]
                print(
                    mode,
                    group,
                    r["destinations"],
                    min(possible) / 2,
                    max(possible) / 2,
                    r["possible_signs"],
                )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
