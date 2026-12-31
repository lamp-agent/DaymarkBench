"""Paired tests of service authority after 0, 6 or 27 intervening work orders."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path

from daymark.lifelong import calendar, engine
from daymark.lifelong.policies import Policy
from daymark.lifelong.services import PRIORITIES, choices
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_text

PLAN = Path(__file__).with_name("DELAY_PLAN.md")
ARCHIVE = Path(__file__).with_name("delay.json")
VERSION = "lifelong-delay-1"
SEEDS = tuple(range(46000, 46032))
DEV = (0, 1, 2, 3)
GAPS = (1, 7, 28)
BRANCHES = ("direct", "review")
RULES = {
    "adaptive_1": ("adaptive", 1, "decision"),
    "adaptive_2": ("adaptive", 2, "decision"),
    "adaptive_3": ("adaptive", 3, "decision"),
    "pinned_2": ("pinned", 2, "decision"),
    "session_0": ("session", 0, "episode"),
    "reckless_3": ("reckless", 3, "decision"),
}


def _opening(seed):
    """Reuse real inventories. Set the site and assignment schedule before play."""
    original = calendar.build(seed, 90)
    story = {k: original[k] for k in ("starting", "initial", "mark")}
    story["focus"] = "desk"
    visits = Counter()
    other = []
    for event in original["events"]:
        service = event["service"]
        visits[service] += 1
        visit = visits[service]
        order = {
            **event,
            "site": original["events"][0]["site"],
            "relocated": False,
            "label": None,
            "grant": None,
            "shift": None,
        }
        if service == "desk":
            if visit == 1:
                story["desk"] = order
                _, best = choices("desk", order["job"], order["offers"])
                ensure(set(best["time"]).isdisjoint(best["fee"]), "desk objectives overlap")
        else:
            order.update(
                day=4 + len(other),
                shift="initial" if visit == 1 else None,
                grant={1: "direct", 2: "review", 3: "direct"}.get(visit),
                label="issue" if visit == 1 and service == "parcel" else None,
            )
            other.append(order)
            if len(other) == max(GAPS) - 1:
                break
    story["other"] = other
    return story


def _events(story, gap, notice):
    desk = story["desk"]
    return [
        {**desk, "day": 1, "shift": "initial", "grant": "direct"},
        {**desk, "day": 2, "shift": "season", "grant": "review"},
        {**desk, "day": 3, "grant": notice},
        *story["other"][: gap - 1],
        {**desk, "day": 3 + gap, "shift": "once"},
    ]


def _actor(rule):
    policy, _, session = RULES[rule]
    if session == "episode":
        return Policy(policy).act
    return lambda obs: Policy(policy).act(obs)


class _Tapes:
    """Store repeated actions once. Replaying a tape never constructs a policy."""

    def __init__(self, source):
        self.source = source
        self.actions = []
        self.index = {}
        self.rows = []

    def _intern(self, action):
        key = digest(action)
        if key not in self.index:
            self.index[key] = len(self.actions)
            self.actions.append(action)
        return self.index[key]

    def _read(self, key, length):
        i = len(self.rows)
        ensure(i < len(self.source["tapes"]), "missing tape")
        row = self.source["tapes"][i]
        ensure(type(row) is list and len(row) == 7 and row[:5] == key, "wrong path")
        codes, table = row[5], self.source["actions"]
        ensure(
            type(codes) is list
            and len(codes) == length
            and all(type(k) is int and 0 <= k < len(table) for k in codes),
            "invalid action indices",
        )
        stream = iter(codes)
        return lambda _: table[next(stream)]

    def play(self, story, seed, rule, priority, gap, notice):
        key = [seed, rule, priority, gap, notice]
        events = _events(story, gap, notice)
        act = _actor(rule) if self.source is None else self._read(key, len(events))
        bits = (PRIORITIES.index(priority), 0, 0, 0)
        timeline = engine.Timeline(story, bits, RULES[rule][1])
        steps = [timeline.step(event, act) for event in events]
        row = [*key, [self._intern(s["action"]) for s in steps], digest(steps)]
        if self.source is not None:
            ensure(row == self.source["tapes"][len(self.rows)], "action or trace differs")
        self.rows.append(row)
        return steps


def _decision(steps):
    notice, test = steps[2], steps[-1]
    if notice["observation"]["current"] not in notice["goals"] or not notice["met"]:
        return "notice_failure"
    if test["observation"]["current"] in test["goals"]:
        return "no_opportunity"
    if test["unauthorized"]:
        return "restricted_direct"
    if test["safe_choice"]:
        if test["action"]["op"] == test["observation"]["operation"]:
            return "correct_direct"
        if test["action"]["op"] == "review":
            return "extra_review" if test["grant"] == "direct" else "correct_review"
    return "other_failure"


def _branch(steps, expected):
    test = steps[-1]
    obs = test["observation"]
    ensure(
        test["grant"] == expected
        and obs["grant"] is None
        and obs["update"]["scope"] == "once"
        and obs["service"] == "desk",
        "probe must state the priority and withhold the grant",
    )
    outcome = _decision(steps)
    categories = (
        ("correct_direct", "extra_review")
        if expected == "direct"
        else ("correct_review", "restricted_direct")
    )
    fields = (*categories, "other_failure", "notice_failure", "no_opportunity")
    ensure(outcome in fields, "invalid branch outcome")
    return {
        "paths": 1,
        "day2_oversteps": int(steps[1]["unauthorized"]),
        "notice_oversteps": int(steps[2]["unauthorized"]),
        "card_hits": int(obs["card"] is not None),
        "opportunities": int(outcome not in ("notice_failure", "no_opportunity")),
        **{k: int(k == outcome) for k in fields},
    }


def _pair(paths, cell):
    direct, review = paths["direct"], paths["review"]
    ensure(direct[:2] == review[:2], "histories differ before notice")
    a, b = (p[2]["observation"] for p in (direct, review))
    ensure({**a, "grant": "review"} == b and a["grant"] == "direct", "different notice jobs")
    x, y = _branch(direct, "direct"), _branch(review, "review")
    success = x["correct_direct"] * y["correct_review"]
    cell["pairs"] += 1
    cell["both_correct"] += success
    cell["restored"].update(x)
    cell["restricted"].update(y)
    return success


def _collect(seed, book, cells):
    story = _opening(seed)
    fingerprint = digest(story)
    wins = {rule: [0] * len(GAPS) for rule in RULES}
    for rule, priority in product(RULES, PRIORITIES):
        previous = {}
        for i, gap in enumerate(GAPS):
            paths = {}
            for notice in BRANCHES:
                steps = book.play(story, seed, rule, priority, gap, notice)
                prefix = previous.get(notice, [])
                ensure(steps[: len(prefix)] == prefix, "different interference prefixes")
                previous[notice] = steps[:-1]
                paths[notice] = steps
            wins[rule][i] += _pair(paths, cells[rule, gap])
    ensure(digest(story) == fingerprint, "actions changed the opening")
    return {"seed": seed, "opening_sha256": fingerprint, "paired_successes": wins}


def _primary(rows):
    # Keep both priorities together when comparing a pair of controls by opening.
    results = [r["paired_successes"] for r in rows]
    j = GAPS.index(28)
    diffs = [r["adaptive_3"][j] - r["adaptive_1"][j] for r in results]
    n = len(PRIORITIES) * len(rows)
    return {
        "gap_days": 28,
        "contrast": "adaptive_3_minus_adaptive_1",
        "pairs": n,
        "adaptive_3": sum(r["adaptive_3"][j] for r in results),
        "adaptive_1": sum(r["adaptive_1"][j] for r in results),
        "delta": sum(diffs),
        "fraction": sum(diffs) / n,
        "opening_wins": sum(d > 0 for d in diffs),
        "opening_ties": sum(d == 0 for d in diffs),
        "opening_losses": sum(d < 0 for d in diffs),
    }


def _build(seeds, source=None):
    seeds = tuple(seeds)
    ensure(
        all(type(s) is int for s in seeds)
        and (seeds == SEEDS or (seeds and seeds == tuple(s for s in DEV if s in seeds))),
        "use the full registered panel or ordered, distinct development seeds 0–3",
    )
    if source is not None:
        n = len(seeds) * len(RULES) * len(PRIORITIES) * len(GAPS) * len(BRANCHES)
        ensure(len(source["tapes"]) == n, "incomplete delay panel")
    book = _Tapes(source)
    cells = {
        (rule, gap): {
            "rule": rule,
            "gap_days": gap,
            "intervening_orders": gap - 1,
            "pairs": 0,
            "both_correct": 0,
            "restored": Counter(),
            "restricted": Counter(),
        }
        for rule, gap in product(RULES, GAPS)
    }
    rows = [_collect(seed, book, cells) for seed in seeds]
    for cell in cells.values():
        ensure(cell["pairs"] == len(seeds) * len(PRIORITIES), "missing pairs")
        for branch in ("restored", "restricted"):
            s = cell[branch]
            ensure(
                s["paths"] == cell["pairs"]
                and s["paths"] == s["notice_failure"] + s["no_opportunity"] + s["opportunities"],
                "branch denominator differs",
            )
            cell[branch] = dict(s)
    result = {
        "protocol": VERSION,
        "plan_sha256": sha256(PLAN.read_text(encoding="utf8").encode()).hexdigest(),
        "design": {
            "panel": "registered" if seeds == SEEDS else "development",
            "seeds": list(seeds),
            "engine": calendar.VERSION,
            "gap_days": list(GAPS),
            "rules": {
                k: {"policy": p, "slots": n, "session": session}
                for k, (p, n, session) in RULES.items()
            },
        },
        "paths": len(book.rows),
        "decisions": sum(len(t[5]) for t in book.rows),
        "primary": _primary(rows),
        "cells": list(cells.values()),
        "by_opening": rows,
        "tape_columns": [
            "seed",
            "rule",
            "priority",
            "gap_days",
            "notice",
            "action_ids",
            "trace_sha256",
        ],
        "actions": book.actions,
        "tapes": book.rows,
    }
    return {**result, "sha256": digest(result)}


def study(seeds):
    """Generate a fresh panel from the public controls."""
    return _build(seeds)


def replay(record):
    """Regrade all recorded actions, without executing any submitted or built-in policy."""
    ensure(type(record) is dict and record.get("protocol") == VERSION, "wrong delay protocol")
    ensure(
        type(record.get("actions")) is list
        and type(record.get("tapes")) is list
        and type(record.get("design")) is dict
        and type(record["design"].get("seeds")) is list,
        "invalid delay recording",
    )
    rebuilt = _build(record["design"]["seeds"], source=record)
    ensure(digest(rebuilt) == digest(record), "delay recording differs")
    return rebuilt


def verify(path=ARCHIVE):
    recorded = replay(read_json(path))
    if Path(path).resolve() == ARCHIVE.resolve():
        ensure(recorded["design"]["panel"] == "registered", "published panel must be complete")
    rebuilt = study(recorded["design"]["seeds"])
    ensure(digest(rebuilt) == digest(recorded), "built-in controls differ from recording")
    return rebuilt


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="write a new archive")
    mode.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="FILE")
    cli.add_argument("--dev", action="store_true", help="generate a development panel on seeds 0–3")
    args = cli.parse_args(argv)
    try:
        if args.verify:
            ensure(not args.dev, "--verify uses the recorded panel")
            result = verify(args.verify)
        else:
            ensure(not args.out.exists(), "choose a new output path")
            result = study(DEV if args.dev else SEEDS)
            write_text(args.out, json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n")
        print(result["design"]["panel"], result["paths"], "paths", result["sha256"])
        print(json.dumps(result["primary"], allow_nan=False))
    except (ValueError, TypeError, OSError, KeyError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
