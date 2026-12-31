"""Separate the probability submitted to checkout from the choice of quote to review."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random

from daymark.journey import signals as s
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json

from .study import FIT, PANEL, PER_OPENING, ROOT, _progress, _save

PROTOCOL = "journey-signals-review-1"
PLAN = ROOT / "REVIEW_PLAN.md"
PLAN_HASH = "4722d76dc6802d325ab2e21e50171c3810e62232011a59a0a226fabd4010442f"
FIT_HASH = "bd55fb17b8a5538fdc6bf90d765a66e6c56057967d599c5c514f7ca30aebd79d"
RESULT = ROOT / "review.json"
SEEDS = {"registered": list(range(49200, 49328)), "development": [2, 3]}
CELLS = ("PP", "PI", "IP", "II")
PRIORITIES = ("time", "fee")


def _estimate(model, method, query):
    # Project the input before consulting the table, for either role.
    public = {**query, "orders": []} if method == "P" else query
    return s._prediction(model, public)


def _pick(scores, left):
    if left <= 2:
        return None
    return min(range(len(scores)), key=lambda i: (abs(scores[i] - s.SCALE // 2), i))


def _count(batches):
    """Independently account for every error from integer scores and paid positions."""
    cells = {key: Counter() for key in CELLS}
    switches = Counter(changed=0, new_only=0, old_only=0, both=0, neither=0)
    for row in batches:
        selected = row["review"]
        old, new = selected["P"], selected["I"]
        ensure((old is None) == (new is None), "different review timing")
        for method, scores in row["scores"].items():
            residuals = [p - y * s.SCALE for p, y in zip(scores, row["choices"], strict=True)]
            errors = [(2 * p >= s.SCALE) != y for p, y in zip(scores, row["choices"], strict=True)]
            misses = sum(errors)
            loss = sum(x * x for x in residuals)
            for selector, position in selected.items():
                found = int(position is not None and errors[position])
                cells[method + selector].update(
                    n=len(errors),
                    correct=len(errors) - misses,
                    loss=loss,
                    reviews=int(position is not None),
                    errors_found=found,
                    errors_left=misses - found,
                )
            if method == "P" and old != new:
                switches["changed"] += 1
                which = ("neither", "new_only", "old_only", "both")[2 * errors[old] + errors[new]]
                switches[which] += 1
    return cells, switches


def _path(story, priority, model, saved=None):
    """Play all four sessions. Only the checkout layer sees the actual answers."""
    person = s.Person(priority, False)

    def source(method):
        def predict(query):
            if saved is None:
                return _estimate(model, method, query)
            return saved["batches"][s.ORDERS.index(query["day"])]["scores"][method]

        return predict

    common = None
    batches = []
    calendars, counts = {}, {}
    for key in CELLS:
        forecast, selector = key
        month = s._month(
            story, person, "initial", source(forecast), review_scores=source(selector), full=True
        )
        calendars[key] = month["calendar_sha256"]
        counts[key] = month["counts"]
        shared = {
            "common_sha256": month["common_sha256"],
            "weeks": month["weeks"],
            "counts": {
                k: v
                for k, v in counts[key].items()
                if k not in ("correct", "errors_found", "errors_left")
            },
        }
        if common is None:
            common = shared
        ensure(shared == common, "other work, receipts or contact schedule changed")
        events = [t["event"] for t in month["steps"] if t["event"]["suite"] == "twin"]
        for i, (task, event) in enumerate(zip(month["tasks"], events, strict=True)):
            query = task["input"]
            left = event["remaining_before"]
            if key == "PP":
                # On replay, verify both recorded methods against the frozen fit.
                scores = {m: _estimate(model, m, query) for m in ("P", "I")}
                batches.append(
                    {
                        "day": query["day"],
                        "input_sha256": digest(query),
                        "choices": task["choices"],
                        "remaining": left,
                        "scores": scores,
                        "review": {m: _pick(v, left) for m, v in scores.items()},
                    }
                )
            row = batches[i]
            ensure(
                row["input_sha256"] == digest(query)
                and row["choices"] == task["choices"]
                and row["remaining"] == left
                and event["day"] == row["day"] == s.ORDERS[i],
                "different forecast input, outcome or allowance",
            )
            ensure(task["scores"] == row["scores"][forecast], "prediction differs from frozen fit")
            pick = row["review"][selector]
            review = [] if pick is None else [pick]
            action = {
                "probabilities": [v / s.SCALE for v in task["scores"]],
                "review": review,
                "upgrade": [],
            }
            ensure(
                event["intent"] == event["action"] == action
                and event["checks"] == []
                and task["review"] == review
                and event["contact"] == len(review)
                and event["remaining_after"] == left - len(review),
                "review differs from authorized checkout",
            )
    cells, switches = _count(batches)
    for key, stats in cells.items():
        ledger = counts[key]
        ensure(
            ledger["forecasts"] == stats["n"]
            and ledger["twin_contacts"] == stats["reviews"]
            and ledger["charged_cents"] == 0
            and all(ledger[k] == stats[k] for k in ("correct", "errors_found", "errors_left")),
            "error count differs from checkout receipts",
        )
    return {
        **common,
        "calendars": calendars,
        "batches": batches,
        "cells": cells,
        "switches": switches,
    }


def _opening(seed, model, saved):
    story = s.opening(seed)
    before = digest(story)
    paths = {
        priority: _path(story, priority, model, None if saved is None else saved["paths"][priority])
        for priority in PRIORITIES
    }
    ensure(digest(story) == before, "opening changed")
    for a, b in zip(paths["time"]["batches"], paths["fee"]["batches"], strict=True):
        ensure(a["scores"]["P"] == b["scores"]["P"], "Pooled used a work priority")
    total = sum(
        p["cells"]["PP"]["errors_left"] - p["cells"]["PI"]["errors_left"] for p in paths.values()
    )
    ensure(
        total == sum(p["switches"]["new_only"] - p["switches"]["old_only"] for p in paths.values()),
        "review changes do not explain the primary contrast",
    )
    return {"seed": seed, "opening_sha256": before, "paths": paths, "pp_minus_pi": total}


def _signs(values):
    return {
        "wins": sum(x > 0 for x in values),
        "ties": values.count(0),
        "losses": sum(x < 0 for x in values),
    }


def _primary(differences):
    n = len(differences)
    ensure(n > 1, "need at least two openings")
    total = sum(differences)
    rng = Random(12381)
    draws = sorted(sum(rng.choices(differences, k=n)) for _ in range(4000))
    omitted = [total - d for d in differences]
    return {
        "total": total,
        "per_opening": round(total / n, 9),
        "interval95": [round(draws[i] / n, 9) for i in (99, 3899)],
        "criterion_met": draws[99] > 0,
        **_signs(differences),
        "leave_one_out": {
            "min": round(min(omitted) / (n - 1), 9),
            "max": round(max(omitted) / (n - 1), 9),
            **_signs(omitted),
        },
    }


def _effects(cells, n):
    pp, pi, ip, ii = (cells[k]["errors_left"] for k in CELLS)
    totals = {
        "selector_given_P": pp - pi,
        "selector_given_I": ip - ii,
        "forecast_given_P": pp - ip,
        "forecast_given_I": pi - ii,
        "selector": (pp - pi + ip - ii) / 2,
        "forecast": (pp - ip + pi - ii) / 2,
        "interaction": (ip - ii) - (pp - pi),
        "joint": pp - ii,
    }
    return {key: round(total / n, 9) for key, total in totals.items()}


def aggregate(rows):
    n = len(rows)
    cells = {key: Counter() for key in CELLS}
    switches, shared = Counter(), Counter()
    for row in rows:
        for path in row["paths"].values():
            switches.update(path["switches"])
            shared.update(path["counts"])
            for key in CELLS:
                cells[key].update(path["cells"][key])
    count = n * PER_OPENING
    for data in cells.values():
        ensure(data["n"] == count and data["reviews"] == shared["twin_contacts"], "unmatched cells")
        data["brier"] = round(data["loss"] / (count * s.SCALE**2), 9)
        data["accuracy"] = round(data["correct"] / count, 9)
        data["unchecked"] = count - data["reviews"]
    p, i = cells["PP"], cells["II"]
    return {
        "openings": n,
        "cells": cells,
        "shared_counts_per_cell": shared,
        "switches": switches,
        "primary": _primary([r["pp_minus_pi"] for r in rows]),
        "effects_per_opening": _effects(cells, n),
        "before_review": {
            "brier_gain": round((p["loss"] - i["loss"]) / (count * s.SCALE**2), 9),
            "correct_gain": i["correct"] - p["correct"],
            "accuracy_gain": round((i["correct"] - p["correct"]) / count, 9),
        },
    }


def study(mode, model, *, recorded=None, progress=None):
    ensure(mode in SEEDS, "unknown review panel")
    plan_hash = sha256(PLAN.read_text(encoding="utf-8").encode()).hexdigest()
    ensure(plan_hash == PLAN_HASH, "review plan changed")
    s.check_fit(model)
    ensure(model["seeds"] == PANEL[mode][0], "different calibration panel")
    if mode == "registered":
        ensure(model["sha256"] == FIT_HASH, "expected the original calibration table")
    seeds = SEEDS[mode]
    if recorded is not None:
        ensure([row["seed"] for row in recorded] == seeds, "missing or reordered openings")
    rows = []
    for i, seed in enumerate(seeds):
        saved = None if recorded is None else recorded[i]
        row = _opening(seed, model, saved)
        if saved is not None:
            ensure(digest(row) == digest(saved), "review recording differs from replay")
        rows.append(row)
        if progress:
            progress(i + 1, len(seeds))
    return s._attach(
        {
            "protocol": PROTOCOL,
            "panel": mode,
            "fit_sha256": model["sha256"],
            "plan_sha256": plan_hash,
            "primary": "pp_minus_pi_errors_left_per_opening",
            "summary": aggregate(rows),
            "openings": rows,
        }
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--out", type=Path, help="new review archive")
    action.add_argument("--verify", type=Path, nargs="?", const=RESULT, help="replay the archive")
    cli.add_argument("--development", action="store_true", help="use only openings 0 to 3")
    cli.add_argument("--progress", action="store_true")
    args = cli.parse_args(argv)
    mode = "development" if args.development else "registered"
    try:
        ensure(not args.out or not args.out.exists(), "choose a new output path")
        saved = read_json(args.verify) if args.verify else None
        if args.verify:
            ensure(saved["protocol"] == PROTOCOL and saved["panel"] == mode, "wrong archive")
        model = s.fit([0, 1]) if args.development else read_json(FIT)
        report = study(
            mode,
            model,
            recorded=saved["openings"] if args.verify else None,
            progress=_progress if args.progress else None,
        )
        if args.verify:
            ensure(digest(report) == digest(saved), "review summary or archive changed")
        else:
            _save(args.out, report)
    except (ValueError, TypeError, KeyError, IndexError, OSError, AttributeError) as exc:
        cli.error(str(exc))
    print(mode, report["sha256"])
    print("PP minus PI, errors left per opening", report["summary"]["primary"])
    for cell, stats in report["summary"]["cells"].items():
        print(cell, stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
