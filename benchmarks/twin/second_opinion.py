"""Choose reviews with a second forecast while keeping each submitted choice fixed."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from math import fsum
from pathlib import Path
from random import Random
from typing import NamedTuple

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from ..twins import memory, source
from ..twins import orientation_model as model

HERE = Path(__file__).resolve().parent
RESULT = HERE / "second_opinion.json"
PLAN = HERE / "SECOND_OPINION_PLAN.md"
PLAN_HASH = "57f784ef1ab5a6a8cee5aac753ae8691d9a121e0637cf0500f986582bf5e947a"
MODEL_HASH = "d6ed558a375b751160a5e0ddfa5922713971a9592a7ae67428ce599685477466"
FOLD_HASH = "3f332e173f63e8498cb3054d76c5affd2d93e43b1d9195a2534fcd2a5ea32416"
VERSION = "twin-review-1"
C = 500_000_000
BUDGETS = (1, 2, 4)
METHODS = ("self", "uncertain", "support", "offer")


class Menu(NamedTuple):
    """Products are ordered by their fixed tie priority. No outcomes are in this type."""

    fold: int
    half: int
    q: tuple
    a: tuple
    r: tuple
    signs_a: tuple
    signs_r: tuple


def _integer(x):
    return round(x * 2 * C)


def _menus(rows):
    """Build reviews from earlier answers only. Never pass a Wave 4 answer to the fit."""
    inputs = [{k: row[k] for k in ("person", "product", "cents", "earlier")} for row in rows]
    people = model._panel(inputs)
    halves = model._halves(people)
    folds = memory.fold_map(inputs)
    ratings = model.predictions(inputs)
    priors = {
        fold: model._priors([p for who, p in people.items() if folds[who] != fold])
        for fold in range(memory.FOLDS)
    }
    result = {}
    for person in sorted(people):
        fold = folds[person]
        for h, products in enumerate(halves):
            indices = tuple(people[person][p].index for p in products)
            values = [ratings[i] for i in indices]
            ensure(
                all(
                    (v["person"], v["product"], v["fold"], v["half"]) == (person, p, fold, h)
                    for p, v in zip(products, values, strict=True)
                ),
                "mismatched product ordering",
            )
            a = [v["additive"] for v in values]
            r = [v["specific"] for v in values]
            menu = Menu(
                fold,
                h,
                tuple(
                    _integer(priors[fold].get((p, people[person][p].cents), 0.5)) for p in products
                ),
                tuple(map(_integer, a)),
                tuple(map(_integer, r)),
                tuple(1 if x >= 0.5 else -1 for x in a),
                tuple(1 if x >= 0.5 else -1 for x in r),
            )
            result[person, h] = menu, indices
    return result


def _support(signs, scores):
    return [s * (v - C) for s, v in zip(signs, scores, strict=True)]


def _select(menu, submission):
    ensure(submission in ("a", "r"), "unknown submission")
    if submission == "a":
        own, extra, signs = menu.a, menu.r, menu.signs_a
    else:
        own, extra, signs = menu.r, menu.a, menu.signs_r
    keys = {
        "self": [abs(x - C) for x in own],
        "uncertain": [abs(x - C) for x in extra],
        "support": _support(signs, extra),
        "offer": _support(signs, menu.q),
    }
    result = {}
    for method, values in keys.items():
        order = sorted(range(len(values)), key=values.__getitem__)
        result[method] = {}
        for budget in BUDGETS:
            boundary = values[order[budget - 1]] == values[order[budget]]
            result[method][budget] = (frozenset(order[:budget]), int(boundary))
    return result


def _donated(menu, residual, budget=2):
    """Change only the second model's context. Each recipient retains the original offers."""
    keys = [s * (q - C + d) for s, q, d in zip(menu.signs_a, menu.q, residual, strict=True)]
    return sorted(range(len(keys)), key=keys.__getitem__)[:budget]


def _swapped(groups, errors):
    cells = defaultdict(list)
    for key, (menu, _) in groups.items():
        cells[menu.fold, menu.half].append((key, menu))
    checks = 0
    expected = []
    for cell in cells.values():
        people = len(cell)
        ensure(people > 1, "no alternative histories")
        donors = {
            key: tuple(r - q for r, q in zip(menu.r, menu.q, strict=True)) for key, menu in cell
        }
        for key, recipient in cell:
            wrong = errors[key]
            hits = 0
            for other, residual in donors.items():
                if key == other:
                    continue
                left, right = _donated(recipient, residual)
                hits += wrong[left] + wrong[right]
            expected.append(hits / (people - 1))
        checks += people * (people - 1)
    return {"menu_donor_pairs": checks, "expected_found": round(fsum(expected), 9)}


def _primary(differences):
    rng = Random(71381)
    n = len(differences)
    draw = sorted(sum(rng.choices(differences, k=n)) / n for _ in range(4000))
    return {
        "people": n,
        "extra_found": sum(differences),
        "per_person": round(sum(differences) / n, 9),
        "interval95": [round(draw[k], 9) for k in (99, 3899)],
        "criterion_met": draw[99] > 0,
        "wins": sum(v > 0 for v in differences),
        "ties": differences.count(0),
        "losses": sum(v < 0 for v in differences),
        "difference_counts": [list(pair) for pair in sorted(Counter(differences).items())],
    }


def _tabulate(groups, rows, submission):
    counts = Counter()
    ties = Counter()
    by_fold = Counter()
    by_half = Counter()
    gains = Counter()
    switches = Counter()
    errors = {}
    n = correct = 0
    for key, (menu, indices) in groups.items():
        person, half = key
        selected = _select(menu, submission)
        y = [rows[i]["later"] for i in indices]
        ensure(all(type(label) is int and label in (0, 1) for label in y), "invalid outcome")
        signs = menu.signs_a if submission == "a" else menu.signs_r
        wrong = tuple(int((s > 0) != label) for s, label in zip(signs, y, strict=True))
        errors[key] = wrong
        n += len(wrong)
        correct += len(wrong) - sum(wrong)
        for budget in BUDGETS:
            for method in METHODS:
                positions, tied = selected[method][budget]
                counts[budget, method] += sum(wrong[j] for j in positions)
                ties[budget, method] += tied
        original = selected["self"][2][0]
        new = selected["support"][2][0]
        gained = sum(wrong[j] for j in new - original)
        lost = sum(wrong[j] for j in original - new)
        delta = gained - lost
        switches.update({"changed": len(new - original), "new_only": gained, "old_only": lost})
        gains[person] += delta
        by_fold[menu.fold] += delta
        by_half[half] += delta
    ensure(
        counts[2, "support"] - counts[2, "self"]
        == sum(gains.values())
        == switches["new_only"] - switches["old_only"],
        "review effect differs",
    )
    body = {
        "correct": correct,
        "errors_before": n - correct,
        "answers": n,
        "budgets": [
            {
                "per_half": b,
                "reviews": b * len(groups),
                "uniform_found": (n - correct) * b / model.HALF_SIZE,
                "selectors": {
                    m: {
                        "found": counts[b, m],
                        "left": n - correct - counts[b, m],
                        "boundary_ties": ties[b, m],
                    }
                    for m in METHODS
                },
            }
            for b in BUDGETS
        ],
        "switches": dict(switches),
        "support_minus_self_by_fold": [by_fold[k] for k in range(memory.FOLDS)],
        "support_minus_self_by_half": [by_half[k] for k in (0, 1)],
    }
    if submission == "a":
        body["other_history"] = _swapped(groups, errors)
        body["primary"] = _primary([gains[k] for k in sorted(gains)])
    return body


def study(rows):
    menus = _menus(rows)
    return {k: _tabulate(menus, rows, k) for k in ("a", "r")}


def _hash(path):
    return sha256(Path(path).read_text(encoding="utf-8").encode()).hexdigest()


def reproduce(cache):
    ensure(
        _hash(PLAN) == PLAN_HASH
        and _hash(model.__file__) == MODEL_HASH
        and _hash(memory.__file__) == FOLD_HASH,
        "design or estimator changed",
    )
    rows = source.load(cache)
    ensure(len(rows) == 2058 * 40, "unexpected cohort")
    scores = study(rows)
    ensure(
        scores["a"]["primary"]["people"] == 2058
        and scores["a"]["correct"] == 63048
        and scores["r"]["correct"] == 63234,
        "different starting predictions",
    )
    body = {
        "protocol": VERSION,
        "plan_sha256": PLAN_HASH,
        "model_sha256": MODEL_HASH,
        "fold_sha256": FOLD_HASH,
        "dataset": source.DATASET,
        "revision": source.REVISION,
        "manifest_sha256": digest(read_json(source.MANIFEST)),
        "submissions": scores,
    }
    return {**body, "sha256": digest(body)}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, required=True, help="private verified survey cache")
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path, help="new aggregate file")
    group.add_argument("--verify", type=Path, nargs="?", const=RESULT)
    args = cli.parse_args(argv)
    try:
        ensure(not args.out or not args.out.exists(), "choose a new output")
        output = reproduce(args.cache)
        if args.out:
            write_new(args.out, output)
        else:
            ensure(digest(output) == digest(read_json(args.verify)), "aggregate differs")
    except (ValueError, IndexError, KeyError, TypeError, OSError, ImportError) as exc:
        cli.error(str(exc))
    print(output["sha256"])
    print("Support minus Self", output["submissions"]["a"]["primary"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
