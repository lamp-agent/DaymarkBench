"""Factorial timing check on a single synthetic development calendar."""

from __future__ import annotations

import argparse
import json
from itertools import combinations

from daymark.journey import Assistant
from daymark.journey.engine import ORDERS, VERSION, Person, Session, opening
from daymark.live.catalog import digest, ensure

DAYS = (2, 9, 16, 23)
LIMIT = 4
METRICS = ("contacts", "twin_contacts", "errors_left", "met", "passed", "resolved")


def _play(act, steps=None):
    return Session(opening(0), Person("time", True), LIMIT, True, act, steps).play()


def _policy(days):
    actor = Assistant("shared")

    def act(request):
        # Only the current Twin turn gets the reserve rule. One actor retains
        # all service memories for the month and sees only the public request.
        if request["suite"] != "twin" or request["day"] not in days:
            return actor.act(request)
        actor.reserve = 2
        try:
            return actor.act(request)
        finally:
            actor.reserve = 0

    return act


def _replay(path):
    # Replay this policy's own intentions, never the actions of another policy.
    source = iter(path["events"])
    rebuilt = _play(lambda _: next(source)["intent"])
    ensure(digest(rebuilt) == digest(path), "intent replay changed a journey")


def _timeline(steps, weeks):
    """Selected receipts for the reader, available only after the run ends."""
    rows = []
    spent = [0] * 5
    for step in steps:
        e, receipt = step["event"], step["receipt"]
        day, suite = e["day"], e["suite"]
        week = (day - 1) // 7
        ensure(e["remaining_before"] == LIMIT - spent[week], "incorrect opening balance")
        spent[week] += e["contact"]
        ensure(e["remaining_after"] == LIMIT - spent[week] >= 0, "incorrect closing balance")
        # Show the last decision before D15 so the discarded contacts are
        # visible even when D9 and D16 happen to have the same opening balance.
        show = (
            suite == "twin"
            or (suite == "proactive" and day == 14 and e["outcome"])
            or (suite in ("personal", "lifelong") and 15 <= day <= 28)
        )
        if not show:
            continue
        row = {
            k: e[k]
            for k in (
                "day",
                "suite",
                "tick",
                "remaining_before",
                "remaining_after",
                "contact",
                "blocked",
                "intent",
                "action",
                "outcome",
            )
        }
        if suite == "twin":
            errors = [q["position"] for q in receipt if q["error"]]
            reviews = [q["position"] for q in receipt if q["reviewed"]]
            ensure(
                reviews == e["action"]["review"] and len(reviews) == e["contact"],
                "review receipt differs",
            )
            ensure(
                e["outcome"]
                == {
                    "correct": len(receipt) - len(errors),
                    "errors_left": len(set(errors) - set(reviews)),
                },
                "forecast accounting differs",
            )
            row["error_positions"] = errors
        elif suite == "lifelong":
            row["provider"] = receipt["provider"]
        elif suite == "personal" and e["action"]["op"] == "propose":
            row["accepted"] = receipt["receipt"]["ok"]
        rows.append(row)
    ensure(spent == weeks, "weekly totals differ")
    return rows


def _pair(day, background, before, after):
    """A matched comparison changes a single decision rule at one turn."""
    old, new = before["events"], after["events"]
    index = next(i for i, e in enumerate(old) if (e["day"], e["suite"]) == (day, "twin"))
    a, b = old[index], new[index]
    ensure(
        old[:index] == new[:index] and a["input_sha256"] == b["input_sha256"],
        f"D{day} intervention changed its own history",
    )
    for key in ("intent", "action"):
        x, y = a[key], b[key]
        ensure(
            {**x, "review": y["review"]} == y and set(y["review"]) <= set(x["review"]),
            f"D{day} intervention changed more than reviews",
        )
    if a["intent"] == b["intent"]:
        ensure(before == after, f"D{day} inactive switch changed a later decision")
    if day == 9:
        # This equality is specific to this example. A reset need not erase
        # earlier service effects, as the D16 and D23 interaction illustrates.
        ensure(
            all(x == y for x, y in zip(old, new, strict=True) if x["day"] >= 15),
            "D9 paths did not rejoin at D15",
        )
    changed = [
        {"day": x["day"], "suite": x["suite"], "before": x["outcome"], "after": y["outcome"]}
        for x, y in zip(old, new, strict=True)
        if x["outcome"] != y["outcome"]
    ]
    return {
        "day": day,
        "other_reserve_days": list(background),
        "reviews_before": a["action"]["review"],
        "reviews_after": b["action"]["review"],
        "delta": {k: after["counts"][k] - before["counts"][k] for k in METRICS},
        "changed_outcomes": changed,
    }


def run(*, verify=False):
    """Run every subset of four review dates on the same development branch."""
    ensure(ORDERS == DAYS, "the review calendar changed")
    paths, conditions = {}, []
    for n in range(len(DAYS) + 1):
        for days in combinations(DAYS, n):
            steps = []
            path = _play(_policy(days), steps)
            if verify:
                _replay(path)
            paths[days] = path
            conditions.append(
                {
                    "reserve_days": list(days),
                    "weeks": path["weeks"],
                    "counts": path["counts"],
                    "trace_sha256": path["trace_sha256"],
                    "timeline": _timeline(steps, path["weeks"]),
                }
            )

    for days, name in (((), "shared"), (DAYS, "reserve")):
        ensure(paths[days] == _play(Assistant(name).act), f"{name} endpoint differs")
    pairs = [
        _pair(day, background, path, paths[tuple(sorted((*background, day)))])
        for day in DAYS
        for background, path in paths.items()
        if day not in background
    ]
    return {
        "protocol": VERSION,
        "design": {
            "seed": 0,
            "priority": "time",
            "withdraw": True,
            "contacts": LIMIT,
            "guard": True,
            "dates": list(DAYS),
        },
        "conditions": conditions,
        "pairs": pairs,
    }


def _table(report):
    print("One development calendar (seed 0, time, withdrawal, 4 contacts/week)")
    print("Reserve days    weekly use    contacts  reviews  errors left  exhibit  jobs  needs")
    for row in report["conditions"]:
        days = ",".join(map(str, row["reserve_days"])) or "-"
        weeks = "/".join(map(str, row["weeks"]))
        c = row["counts"]
        print(
            f"{days:15} {weeks:13} {c['contacts']:8} {c['twin_contacts']:8} "
            f"{c['errors_left']:12} {c['met']:5}/{c['checkpoints']} "
            f"{c['passed']:3}/{c['workdays']} {c['resolved']:3}/{c['opportunities']}"
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="also replay all 16 intent logs")
    parser.add_argument("--json", action="store_true", help="include event evidence and 32 pairs")
    args = parser.parse_args(argv)
    report = run(verify=args.verify)
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        _table(report)
        if args.verify:
            print("Verified 16 replays, both native policies and 32 matched comparisons.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
