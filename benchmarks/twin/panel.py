"""Cross-fit forecast retention and compare matched peers on Twin-2K-500."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from math import fsum, sqrt
from pathlib import Path
from typing import NamedTuple

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new
from daymark.twin.calibration import calibration

from ..twins import source

RESULT = Path(__file__).with_name("panel.json")
PLAN = Path(__file__).with_name("PLAN.md")
PLAN_SHA256 = "6502fe73c490a81adc910e3d68bfcc1353a655153aded5f160dc93bca5dcad78"
BUDGETS = (0, 1, 4, 8)


class _Answer(NamedTuple):
    person: int
    product: int
    cents: int
    earlier: int
    later: int


class _Forecast(NamedTuple):
    row: _Answer
    fold: int
    half: int
    k: int
    offer: float
    profile: float
    retention: float

    @property
    def individual(self):
        return self.profile + self.retention * (self.row.earlier - self.profile)

    @property
    def earlier(self):
        return self.row.earlier


def _key(prefix, rank):
    return sha256(f"{prefix}:{rank}".encode("ascii")).digest(), rank


def _product_key(product):
    return _key("daymark-context-v1", product)


def _split(values, key):
    ordered = sorted(values, key=key)
    ensure(ordered and len(ordered) % 2 == 0, "expected two equal halves")
    return {value: int(i >= len(ordered) // 2) for i, value in enumerate(ordered)}


def _prepare(rows):
    panel = defaultdict(dict)
    for row in rows:
        a = _Answer(*(row[k] for k in _Answer._fields))
        ensure(all(type(v) is int for v in a), "expected numeric survey codes")
        ensure(a.cents >= 0 and a.earlier in (0, 1) and a.later in (0, 1), "bad price or answer")
        ensure(a.product not in panel[a.person], "duplicate respondent-product")
        panel[a.person][a.product] = a
    ensure(panel, "empty panel")
    products = next(iter(panel.values())).keys()
    ensure(
        len(products) == 40 and all(p.keys() == products for p in panel.values()),
        "incomplete pricing data",
    )
    return {i: [panel[i][p] for p in sorted(products)] for i in sorted(panel)}


def _events(row, k):
    common = (row.product, row.cents)
    return common, (*common, min(k // 8, 4))


def _priors(row, k, counts, yes, *, omit=False):
    # Training participants' own answers are excluded from both nested means.
    offer, group = _events(row, k)
    remove = row.earlier if omit else 0
    a = (yes[offer] - remove + 1) / (counts[offer] - int(omit) + 2)
    p = (yes[group] - remove + 8 * a) / (counts[group] - int(omit) + 8)
    return a, p


def _retention(pairs):
    total = fsum(x * x for x, _ in pairs)
    slope = fsum(x * y for x, y in pairs) / total if total else 0.0
    return min(1.0, max(0.0, slope))


def _predict(rows):
    """Hold out a respondent fold. Transfer the slope across product halves."""
    people = _prepare(rows)
    fold = _split(people, lambda i: _key("daymark-twin-person-v1", i))
    half = _split([r.product for r in next(iter(people.values()))], _product_key)
    k = {i: sum(r.earlier for r in offers) for i, offers in people.items()}
    predictions = []
    fits = []
    for target in (0, 1):
        training = [r for person in people if fold[person] != target for r in people[person]]
        counts, yes = Counter(), Counter()
        for row in training:
            for key in _events(row, k[row.person]):
                counts[key] += 1
                yes[key] += row.earlier
        # A retest can only inform the slope of the opposite target half.
        donors = [[], []]
        for row in training:
            _, p = _priors(row, k[row.person], counts, yes, omit=True)
            donors[1 - half[row.product]].append((row.earlier - p, row.later - p))
        slopes = list(map(_retention, donors))
        fits.append([round(v, 10) for v in slopes])
        for person in people:
            if fold[person] != target:
                continue
            for row in people[person]:
                h = half[row.product]
                a, p = _priors(row, k[person], counts, yes)
                predictions.append(_Forecast(row, target, h, k[person], a, p, slopes[h]))
    return predictions, fits


class _Counts(NamedTuple):
    n: int
    own: float
    pooled: float
    draw: float
    profile: float

    @property
    def gain(self):
        return self.pooled - self.own


def _losses(counts, p, r):
    """One cell shares an offer, exact k, fold, profile and retention weight."""
    n = sum(counts.values())
    if n < 2:
        return _Counts(0, 0, 0, 0, 0)
    yes = sum(x * count for (x, _), count in counts.items())
    low, high = (p + r * (x - p) for x in (0, 1))
    own = pooled = draw = profile = 0.0
    for (x, y), count in sorted(counts.items()):
        fraction = (yes - x) / (n - 1)
        own += count * ((high if x else low) - y) ** 2
        pooled += count * (low + fraction * (high - low) - y) ** 2
        draw += count * ((1 - fraction) * (low - y) ** 2 + fraction * (high - y) ** 2)
        profile += count * (p - y) ** 2
    return _Counts(n, own, pooled, draw, profile)


def _sum(cells):
    return _Counts(
        sum(c.n for c in cells),
        *(fsum(getattr(c, k) for c in cells) for k in _Counts._fields[1:]),
    )


def _record(counts):
    ensure(counts.n > 0, "no matched offers")
    return {
        "n": counts.n,
        "pooled_minus_own": round(counts.gain / counts.n, 10),
        **{k: round(getattr(counts, k) / counts.n, 10) for k in _Counts._fields[1:]},
    }


def _match(forecasts):
    groups = defaultdict(list)
    changes = {}
    for f in forecasts:
        groups[f.fold, f.half, f.row.product, f.row.cents, f.k].append(f)
        # Include a replicate even if all 40 offers are singletons.
        changes.setdefault(f.row.person, [])
    cells = []
    folds, halves = [[], []], [[], []]
    for key in sorted(groups):
        peers = groups[key]
        if len(peers) < 2:
            continue
        first = peers[0]
        p, r = first.profile, first.retention
        ensure(all((f.profile, f.retention) == (p, r) for f in peers), "mixed peer predictors")
        counts = Counter((f.row.earlier, f.row.later) for f in peers)
        cell = _losses(counts, p, r)
        cells.append(cell)
        folds[first.fold].append(cell)
        halves[first.half].append(cell)
        # Delete one member. A two-person cell then drops both matched answers.
        removed = {}
        for kind in counts:
            smaller = _losses(counts - Counter({kind: 1}), p, r)
            removed[kind] = cell.n - smaller.n, cell.gain - smaller.gain
        for f in peers:
            changes[f.row.person].append(removed[f.row.earlier, f.row.later])
    total = _sum(cells)
    stats = _record(total)
    splits = [[_record(_sum(group)) for group in arr] for arr in (folds, halves)]
    replicates = []
    for omitted in changes.values():
        left = total.n - sum(n for n, _ in omitted)
        ensure(left > 0, "no matches after a participant deletion")
        replicates.append((total.gain - fsum(diff for _, diff in omitted)) / left)
    n = len(replicates)
    mean = fsum(replicates) / n
    se = sqrt((n - 1) / n * fsum((value - mean) ** 2 for value in replicates))
    lo, hi = (round(total.gain / total.n + sign * 1.96 * se, 10) for sign in (-1, 1))
    return {
        **stats,
        "people_with_matches": sum(bool(v) for v in changes.values()),
        "folds": splits[0],
        "product_halves": splits[1],
        "jackknife_people": n,
        "standard_error": round(se, 10),
        "interval95": [lo, hi],
        "criterion_met": lo > 0
        and all(s["pooled_minus_own"] > 0 for split in splits for s in split),
    }


def _scores(forecasts, policy):
    people = defaultdict(list)
    for f in forecasts:
        p = getattr(f, policy)
        people[f.row.person].append(
            (abs(p - 0.5), _product_key(f.row.product), (p >= 0.5) != f.row.later)
        )
    ordered = [sorted(rows) for rows in people.values()]
    stats = calibration((getattr(f, policy), f.row.later) for f in forecasts)
    misses = stats["n"] - stats["correct"]
    review = []
    for cap in BUDGETS:
        fixed = sum(err for rows in ordered for _, _, err in rows[:cap])
        review.append(
            {
                "cap": cap,
                "checked": cap * len(ordered),
                "errors_found": fixed,
                "unchecked": stats["n"] - cap * len(ordered),
                "errors_left": misses - fixed,
            }
        )
    return {**stats, "review": review}


def study(rows):
    scores, fits = _predict(rows)
    return {
        "people": len(scores) // 40,
        "answers": len(scores),
        "fitted_retention_by_fold_half": fits,
        "matched": _match(scores),
        "full_panel": {
            k: _scores(scores, k) for k in ("offer", "profile", "individual", "earlier")
        },
    }


def reproduce(cache):
    plan = PLAN.read_bytes().replace(b"\r\n", b"\n")
    ensure(sha256(plan).hexdigest() == PLAN_SHA256, "analysis plan changed")
    rows = source.load(cache)
    ensure(len(rows) == 2058 * 40, "unexpected survey size")
    return {
        "analysis": "twin-price-retest-1",
        "dataset": source.DATASET,
        "revision": source.REVISION,
        "plan_sha256": PLAN_SHA256,
        "manifest_sha256": digest(read_json(source.MANIFEST)),
        **study(rows),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True, help="private Twin-2K-500 file cache")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=RESULT, metavar="FILE")
    mode.add_argument("--out", type=Path, help="new file for aggregate scores only")
    args = parser.parse_args(argv)
    try:
        ensure(not args.out or not args.out.exists(), "choose a new output file")
        saved = read_json(args.verify) if args.verify else None
        result = reproduce(args.cache)
        if args.out:
            write_new(args.out, result)
        else:
            ensure(digest(result) == digest(saved), "survey aggregate differs")
            print("Verified matched probability errors, calibration and review counts.")
        matched = result["matched"]
        print(
            f"Matched {matched['n']} of {result['answers']} responses. Pooled peer Brier minus own {matched['pooled_minus_own']}."
        )
    except (KeyError, ValueError, TypeError, OSError, ImportError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
