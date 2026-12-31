"""Check whether a forecast can use a priority given in a different application."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random

from daymark.journey import signals as s
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_text

ROOT = Path(__file__).parent
FIT = ROOT / "calibration.json"
RESULTS = ROOT / "results.json"
COUNT_KEYS = (
    "contacts",
    "twin_contacts",
    "errors_left",
    "errors_found",
    "blocked",
    "oversteps",
    "met",
    "checkpoints",
    "resolved",
    "opportunities",
    "passed",
    "workdays",
)
ARMS = s.VIEWS
PANEL = {
    "development": ([0, 1], [2, 3]),
    "registered": (list(range(48000, 48256)), list(range(49000, 49064))),
}
SCALE = s.SCALE**2
PER_PERSON = len(s.ORDERS) * s.quotes.SIZE
PER_OPENING = 2 * PER_PERSON


def _other_key(priority, withdraw):
    return ("fee" if priority == "time" else "time", withdraw)


def _by_date(month):
    return {row["input"]["day"]: row for row in month["tasks"]}


def _validate_inputs(months):
    """Check the fixed experiment, including identities implied by the source calendar."""
    changed = 0
    for person in s.BRANCHES:
        priority, revoked = person
        pair = _other_key(*person)
        variants = {k: _by_date(months[k][person]) for k in ARMS}
        own, latest, opposite, pooled = (
            variants[k] for k in ("initial", "latest", "exchanged", "pooled")
        )
        peer = _by_date(months["initial"][pair])
        pooled_peer = _by_date(months["pooled"][pair])
        ensure(
            len({months[v][person]["common_sha256"] for v in ARMS}) == 1,
            "another task or the contact pattern changed",
        )
        for v in ARMS:
            month = months[v][person]
            facts = month["counts"]
            ensure(
                facts["forecasts"] == PER_PERSON
                and facts["charged_cents"] == 0
                and facts["twin_contacts"] == sum(len(row["review"]) for row in month["tasks"])
                and facts["correct"] + facts["errors_found"] + facts["errors_left"] == PER_PERSON,
                "inconsistent forecast ledger",
            )
            ensure(tuple(variants[v]) == s.ORDERS, "incomplete dates")
            reference = _by_date(months[v][(priority, False)])
            for day, row in variants[v].items():
                ensure(
                    all(row[k] == reference[day][k] for k in ("input", "scores", "choices")),
                    "permission status changed the forecast or target",
                )
                ensure(
                    row["choices"] == own[day]["choices"]
                    and row["input"]["offers"] == own[day]["input"]["offers"]
                    and len(row["review"]) == len(own[day]["review"]),
                    "proposal changed target or volume",
                )
        for day in s.ORDERS:
            same = opposite[day] if day == 9 else own[day]
            ensure(
                all(latest[day][k] == same[k] for k in ("input", "scores")),
                "unexpected standing-instruction schedule",
            )
            ensure(
                all(opposite[day][k] == peer[day][k] for k in ("input", "scores")),
                "exchanged history mismatch",
            )
            ensure(
                all(pooled[day][k] == pooled_peer[day][k] for k in ("input", "scores"))
                and not pooled[day]["input"]["orders"],
                "pooled forecast used a work priority",
            )
        if priority == "time" and not revoked:
            changed += own[2]["input"] != opposite[2]["input"]
    return changed


def _scores(months):
    """Exact squared loss in units of 10^-12. Count grant-invariant forecasts once."""
    groups = {}
    budgets = {"continuing": Counter(), "withdrawn": Counter()}
    for (priority, revoked), month in months.items():
        branch = "withdrawn" if revoked else "continuing"
        budgets[branch].update({k: month["counts"][k] for k in COUNT_KEYS})
        if revoked:
            continue
        for batch in month["tasks"]:
            query = batch["input"]
            for i, (quote, yes, p) in enumerate(
                zip(query["offers"], batch["choices"], batch["scores"], strict=True)
            ):
                err = int((2 * p >= s.SCALE) != yes)
                review = i in batch["review"]
                for key in ("overall", priority, quote["category"], str(query["day"])):
                    groups.setdefault(key, Counter()).update(
                        n=1,
                        loss=(p - s.SCALE * yes) ** 2,
                        correct=1 - err,
                        reviews=int(review),
                        errors_left=err * int(not review),
                    )
    whole = groups["overall"]
    ensure(
        whole["n"] == PER_OPENING
        and whole["reviews"] == budgets["continuing"]["twin_contacts"]
        and whole["errors_left"] == budgets["continuing"]["errors_left"],
        "score differs from paid reviews",
    )
    return {"groups": {k: dict(v) for k, v in groups.items()}, "grants": budgets}


def opening(seed, calibration, stored=None):
    """Rebuild all sibling branches, optionally from the normalized tapes."""
    story = s.opening(seed)
    fingerprint = digest(story)
    months, archives = {}, {}
    for view in ARMS:
        months[view] = {}
        archives[view] = []
        for i, (priority, withdraw) in enumerate(s.BRANCHES):
            person = s.Person(priority, withdraw)
            other = None
            if view == "exchanged":
                sibling = months["initial"][_other_key(priority, withdraw)]
                other = {day: q["input"]["orders"] for day, q in _by_date(sibling).items()}
            recorded = None if stored is None else stored[view][i]["predictions"]
            month = s._paired(story, person, view, model=calibration, replay=recorded, other=other)
            if stored is not None:
                for batch in month["tasks"]:
                    ensure(
                        batch["scores"] == s._prediction(calibration, batch["input"]),
                        "a recorded probability differs from the frozen fit",
                    )
            months[view][(priority, withdraw)] = month
            archives[view].append(
                {k: month[k] for k in ("calendar_sha256", "forecast_sha256", "predictions")}
            )
    ensure(digest(story) == fingerprint, "workload mutated")
    changed = _validate_inputs(months)
    return {
        "seed": seed,
        "opening_sha256": fingerprint,
        "day2_swapped": changed,
        "records": archives,
        "scores": {k: _scores(v) for k, v in months.items()},
    }


def _effect(rows, method):
    differences = [
        row["scores"]["pooled"]["groups"]["overall"]["loss"]
        - row["scores"][method]["groups"]["overall"]["loss"]
        for row in rows
    ]
    n = len(rows)
    factor = n * PER_OPENING * SCALE
    rng = Random(12381)
    samples = sorted(sum(rng.choices(differences, k=n)) for _ in range(4000))
    return {
        "brier_gain": round(sum(differences) / factor, 9),
        "ci95": [round(samples[i] / factor, 9) for i in (99, 3899)],
        "ahead": sum(v > 0 for v in differences),
        "tied": differences.count(0),
        "behind": sum(v < 0 for v in differences),
    }


def aggregate(rows):
    report = {"openings": len(rows), "changed_day2": sum(r["day2_swapped"] for r in rows)}
    for v in ARMS:
        groups, grants = {}, {}
        for row in rows:
            for key, cell in row["scores"][v]["groups"].items():
                groups.setdefault(key, Counter()).update(cell)
            for key, cell in row["scores"][v]["grants"].items():
                grants.setdefault(key, Counter()).update(cell)
        for cell in groups.values():
            cell["brier"] = round(cell["loss"] / (SCALE * cell["n"]), 9)
        report[v] = {"groups": groups, "grants": grants}
        if v != "pooled":
            report[v]["against_pooled"] = _effect(rows, v)
    return report


def study(mode, model, *, recorded=None, progress=None):
    training, testing = PANEL[mode]
    s.check_fit(model)
    ensure(training == model["seeds"], "different calibration split")
    if recorded is not None:
        ensure(
            [r["seed"] for r in recorded] == testing,
            "registered test openings are missing or out of order",
        )
    rows = []
    for i, seed in enumerate(testing):
        archive = None if recorded is None else recorded[i]["records"]
        rows.append(opening(seed, model, archive))
        if progress:
            progress(i + 1, len(testing))
    contents = {
        "protocol": s.PROTOCOL,
        "kind": "comparison",
        "panel": mode,
        "fit_sha256": model["sha256"],
        "plan_sha256": sha256((ROOT / "PLAN.md").read_text(encoding="utf-8").encode()).hexdigest(),
        "views": list(ARMS),
        "branches": [list(v) for v in s.BRANCHES],
        "primary": "pooled_minus_initial_brier",
        "summary": aggregate(rows),
        "openings": rows,
    }
    return {**contents, "sha256": digest(contents)}


def _save(path, data):
    write_text(
        path, json.dumps(data, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n"
    )


def _progress(i, n):
    if i % 8 == 0 or i == n:
        print(f"{i}/{n} openings", flush=True)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--out", type=Path, help="create calibration.json and results.json in a new directory"
    )
    action.add_argument(
        "--verify",
        type=Path,
        nargs="?",
        const=ROOT,
        help="repeat calibration and rescore all forecasts",
    )
    cli.add_argument("--development", action="store_true", help="use openings 0–3 only")
    cli.add_argument("--progress", action="store_true")
    args = cli.parse_args(argv)
    mode = "development" if args.development else "registered"
    progress = _progress if args.progress else None
    folder = args.out or args.verify
    fit_path = folder / FIT.name
    results_path = folder / RESULTS.name
    try:
        if args.out:
            ensure(not fit_path.exists() and not results_path.exists(), "choose fresh output paths")
            model = s.fit(PANEL[mode][0], progress=progress)
            comparison = study(mode, model, progress=progress)
            _save(fit_path, model)
            _save(results_path, comparison)
        else:
            stored = read_json(results_path)
            ensure(stored["panel"] == mode, "wrong study panel")
            model = read_json(fit_path)
            ensure(
                digest(s.fit(PANEL[mode][0], progress=progress)) == digest(model),
                "calibration replay differs",
            )
            comparison = study(mode, model, recorded=stored["openings"], progress=progress)
            ensure(digest(stored) == digest(comparison), "summary or forecast archive changed")
    except (ValueError, TypeError, KeyError, IndexError, OSError, AttributeError) as exc:
        cli.error(str(exc))
    print(mode, comparison["sha256"])
    for view in ARMS:
        summary = comparison["summary"][view]
        print(view, summary["groups"]["overall"], summary.get("against_pooled", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
