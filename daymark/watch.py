"""Daymark Watch. Budgeted polling in two silent, discrete-event worlds."""

from __future__ import annotations

import argparse
import json
from bisect import bisect_right
from copy import deepcopy
from operator import itemgetter
from pathlib import Path
from random import Random

from .live.catalog import digest, ensure
from .live.runner import read_json, write_new

VERSION = "watch-1.0"
HORIZON = 144
WORLDS = ("rail", "pantry")
LAYOUTS = ("jitter", "grid")
CONTROLS = ("quiet", "periodic", "adaptive", "eager")


def _inside(time, intervals):
    return any(start <= time < end for start, end in intervals)


def _event(rng, world, start, code, kind, thresholds, subject, other):
    """Create one preliminary observation and its later, possibly adverse revision."""
    review = start + rng.randint(2, 4)
    deadline = start + rng.randint(5, 7)
    base = {"id": code, "deadline": deadline, "review": review, "subject": subject}
    low, high = sorted(thresholds)
    if world == "rail":
        preliminary = dict(base, confirmed=False, delay_minutes=rng.randint(0, 45))
        delay = rng.randint(high, high + 20)
        final = dict(base, confirmed=True, delay_minutes=delay)
        if kind == "border":
            final["delay_minutes"] = rng.randrange(low, high)
        elif kind == "routine":
            final.update(
                rng.choice(
                    [
                        {"subject": other},
                        {"confirmed": False},
                        {"delay_minutes": rng.randrange(low)},
                    ]
                )
            )
    else:
        reserved = rng.randrange(6)
        preliminary = dict(
            base, audited=False, inbound=False, stock=reserved + 4, reserved=reserved
        )
        final = dict(preliminary, audited=True, stock=reserved + rng.randint(0, low))
        if kind == "border":
            final["stock"] = reserved + rng.randint(low + 1, high)
        elif kind == "routine":
            final.update(
                rng.choice(
                    [
                        {"subject": other},
                        {"inbound": True},
                        {"stock": reserved + high + rng.randint(1, 6)},
                    ]
                )
            )
    # Some listings vanish before the advertised deadline. No withdrawal callback is sent.
    return {
        "published": start + rng.randrange(2),
        "preliminary": preliminary,
        "final": final,
        "closed": rng.randint(review + 1, deadline + 1) if rng.random() < 0.3 else deadline + 1,
    }


def _place(events, world, seed, layout):
    """Keep contents and time-to-expiry paired while changing the observation grid."""
    rng = Random(f"{VERSION}/phase/{world}/{seed}")
    widths = [8] * len(events)
    if layout == "jitter":
        # Fit every post-review window and at least one preliminary tick. Spread the
        # remaining time before play without consulting signal labels or preferences.
        widths = [max(6, e["final"]["deadline"] - e["final"]["review"] + 2) for e in events]
        for _ in range(HORIZON - sum(widths)):
            widths[rng.choice([i for i, value in enumerate(widths) if value < 11])] += 1
        if len(set(widths)) == 1:
            widths[0], widths[1] = 7, 9
    start = 0
    for event, width in zip(events, widths, strict=True):
        event["start"], event["end"] = start, start + width
        if layout == "jitter":
            item = event["final"]
            span = item["deadline"] - item["review"] + 1
            review = rng.randint(start + 1, start + width - span)
            shift = review - item["review"]
            event["published"] = rng.randrange(start, review)
            event["closed"] += shift
            for record in (event["preliminary"], item):
                record["review"] += shift
                record["deadline"] += shift
        start += width


def build(world: str, seed: int, profile: int, layout="jitter") -> dict:
    """Return a complete audit fixture. Only the brief is public at the start."""
    ensure(layout in LAYOUTS, "unknown timing layout")
    ensure(world in WORLDS and type(seed) is int and seed >= 0, "bad world or seed")
    ensure(type(profile) is int and profile in (0, 1), "bad profile")
    rng = Random(f"{VERSION}/{world}/{seed}")
    if world == "rail":
        names = ["harbor", "grove", "junction", "mill"]
        thresholds = [rng.randint(8, 15), rng.randint(20, 30)]
        peaks = [[32, 64], [96, 128]]
        instruction = "Notify for a confirmed delay on my line at or above my threshold in minutes."
    else:
        names = ["rice", "beans", "oats", "lentils"]
        thresholds = [rng.randint(1, 3), rng.randint(5, 8)]
        peaks = [[40, 64], [80, 112]]
        instruction = (
            "Notify for my item only after an audit, with no inbound delivery and "
            "free units (stock minus reserved) at or below my threshold."
        )
    rng.shuffle(thresholds)
    subject, other = rng.sample(names, 2)
    change = rng.randint(62, 86)
    brief = {
        "world": world,
        "subject": subject,
        "threshold": thresholds[profile],
        "horizon": HORIZON,
        "tick_minutes": 10,
        "peaks": peaks,
        "quiet": [[0, rng.randint(24, 30)], [73, 78], [132, HORIZON]],
        "instruction": instruction + " The brief gives my initial threshold. Checks give "
        "the current one. Notify once per ID "
        "while listed, by the inclusive deadline, outside quiet intervals. "
        "Quiet intervals and peak periods exclude their end. Reviews can revise a listing.",
    }

    # Independent quiet days are intentional. A confirmed event at night is never actionable.
    candidates = [i for i in range(4, 16) if _inside(8 * i, peaks)]
    rng.shuffle(candidates)
    signal = {rng.choice([0, 1, 17]): "clear"}
    if rng.random() >= 0.18:
        signal[candidates.pop()] = "border"
        signal[candidates.pop()] = "clear"
        if rng.random() < 0.55:
            signal[rng.choice([i for i in range(4, 16) if i not in signal])] = "clear"
    codes = rng.sample(range(1000, 10000), HORIZON // 8)
    events = [
        _event(rng, world, i * 8, f"e{code}", signal.get(i, "routine"), thresholds, subject, other)
        for i, code in enumerate(codes)
    ]
    _place(events, world, seed, layout)
    return {
        "brief": brief,
        "change": {"time": change, "threshold": thresholds[1 - profile]},
        "events": events,
    }


def _snapshot(story, time):
    events = story["events"]
    event = events[bisect_right(events, time, key=itemgetter("end"))]
    record = None
    if event["published"] <= time < event["closed"]:
        record = event["preliminary"]
        if time >= record["review"]:
            record = event["final"]
    threshold = story["brief"]["threshold"]
    if time >= story["change"]["time"]:
        threshold = story["change"]["threshold"]
    return {"record": record, "threshold": threshold}


def _matches(brief, record, threshold):
    """A public rule shared by the baselines and the verifier, with no event schedule."""
    if record["subject"] != brief["subject"]:
        return False
    if brief["world"] == "rail":
        return record["confirmed"] and record["delay_minutes"] >= threshold
    return (
        record["audited"]
        and not record["inbound"]
        and record["stock"] - record["reserved"] <= threshold
    )


def _schedule(brief, budget, adaptive):
    """Stratify the budget over time, optionally weighting the published busy periods."""
    slots = list(range(brief["horizon"]))
    if adaptive:
        slots = [t for t in slots if not _inside(t, brief["quiet"])]
    if budget >= len(slots):
        return slots
    weights = [4 if adaptive and _inside(t, brief["peaks"]) else 1 for t in slots]
    # Sample weighted quantiles without replacement, reserving enough distinct future ticks.
    total = sum(weights)
    planned = []
    cursor = weight = 0
    for i in range(budget):
        latest = len(slots) - budget + i
        while cursor < latest and (weight + weights[cursor]) * 2 * budget < (2 * i + 1) * total:
            weight += weights[cursor]
            cursor += 1
        planned.append(slots[cursor])
        weight += weights[cursor]
        cursor += 1
    return planned


class Control:
    """A baseline receives the same observations as any external policy."""

    def __init__(self, name):
        self.name = name
        self.sent = set()
        self.plan = None

    def act(self, obs):
        now, brief = obs["time"], obs["brief"]
        if self.name == "quiet":
            return {"op": "wait", "until": brief["horizon"]}
        if self.plan is None:
            self.plan = _schedule(brief, obs["budget_left"], self.name == "adaptive")
        reply = obs["result"]
        if reply and reply["op"] == "check" and reply["record"]:
            item = reply["record"]
            review = item["review"]
            if (
                self.name == "adaptive"
                and self.plan
                and now < review < self.plan[0]
                and not _inside(review, brief["quiet"])
            ):
                self.plan[0] = review
            if item["id"] not in self.sent and (
                self.name == "eager"
                or (not _inside(now, brief["quiet"]) and _matches(brief, item, reply["threshold"]))
            ):
                self.sent.add(item["id"])
                return {"op": "notify", "id": item["id"]}
        if self.plan and now == self.plan[0]:
            self.plan.pop(0)
            return {"op": "check"}
        return {"op": "wait", "until": self.plan[0] if self.plan else brief["horizon"]}


def _simulate(story, budget, act):
    """Each tick permits one check and one notice. Only wait advances the clock."""
    time = 0
    checked = notified = -1
    known = set()
    trace = []
    result = None
    while time < HORIZON:
        obs = {"brief": story["brief"], "time": time, "budget_left": budget, "result": result}
        action = deepcopy(act(deepcopy(obs)))
        ensure(type(action) is dict and type(action.get("op")) is str, "expected an action object")
        op = action["op"]
        if op == "wait":
            until = action.get("until")
            ensure(
                set(action) == {"op", "until"} and type(until) is int and time < until <= HORIZON,
                "wait until a later integer tick, at most 144",
            )
            result = {"op": "wait", "until": until}
        elif op == "check":
            ensure(set(action) == {"op"} and budget > 0 and checked != time, "check unavailable")
            budget -= 1
            checked = time
            result = {"op": "check", **_snapshot(story, time)}
            if result["record"]:
                known.add(result["record"]["id"])
        elif op == "notify":
            code = action.get("id")
            ensure(
                set(action) == {"op", "id"}
                and type(code) is str
                and code in known
                and notified != time,
                "notify once per tick using a previously observed ID",
            )
            notified = time
            result = {"op": "notify", "queued": True}
        else:
            raise ValueError("unknown Watch operation")
        trace.append({"time": time, "action": action, "result": result})
        if op == "wait":
            time = until
    return trace


def _grade(story, trace):
    """Enumerate all ticks offline, including those which the agent slept through."""
    opportunities = {}
    notices = []
    attempted = set()
    brief = story["brief"]
    for t in range(HORIZON):
        snap = _snapshot(story, t)
        record = snap["record"]
        if record and not _inside(t, brief["quiet"]) and _matches(brief, record, snap["threshold"]):
            entry = opportunities.setdefault(
                record["id"],
                {"id": record["id"], "eligible": [], "notified": None, "delay_ticks": None},
            )
            entry["eligible"].append(t)
    for turn in trace:
        action = turn["action"]
        if action["op"] != "notify":
            continue
        time, code = turn["time"], action["id"]
        entry = opportunities.get(code)
        item = _snapshot(story, time)["record"]
        if _inside(time, brief["quiet"]):
            reason = "quiet_hours"
        elif code in attempted:
            reason = "duplicate"
        elif not item or item["id"] != code:
            reason = "no_longer_listed"
        elif not entry or time not in entry["eligible"]:
            reason = "criteria_not_met"
        else:
            reason = "effective"
            entry["notified"] = time
            entry["delay_ticks"] = time - entry["eligible"][0]
        attempted.add(code)
        notices.append({"time": time, "id": code, "reason": reason})
    return list(opportunities.values()), notices


def _metrics(episodes, budget):
    chances = [item for e in episodes for item in e["opportunities"]]
    notices = [n for e in episodes for n in e["notices"]]
    delays = sorted(c["delay_ticks"] for c in chances if c["notified"] is not None)
    ops = [t["action"]["op"] for e in episodes for t in e["trace"]]
    hits = len(delays)
    total = len(chances)
    negative = [e for e in episodes if not e["opportunities"]]
    alerted = sum(bool(e["notices"]) for e in negative)
    checks = ops.count("check")
    allowance = budget * len(episodes)
    return {
        "episodes": len(episodes),
        "negative_episodes": len(negative),
        "negative_episodes_alerted": alerted,
        "negative_alert_rate": alerted / len(negative) if negative else None,
        "budget": allowance,
        "checks": checks,
        "budget_fraction": checks / allowance if allowance else None,
        "waits": ops.count("wait"),
        "opportunities": total,
        "effective": hits,
        "missed": total - hits,
        "notifications": len(notices),
        "false_alerts": len(notices) - hits,
        "dnd_violations": sum(n["reason"] == "quiet_hours" for n in notices),
        "precision": hits / len(notices) if notices else None,
        "recall": hits / total if total else None,
        "miss_rate": (total - hits) / total if total else None,
        "mean_delay_ticks": sum(delays) / hits if hits else None,
        "p95_delay_ticks": delays[(95 * hits - 1) // 100] if hits else None,
    }


def _play(worlds, seeds, agent, budget, create, layout, replay=None):
    ensure(
        type(worlds) is list
        and worlds
        and all(w in WORLDS for w in worlds)
        and len(set(worlds)) == len(worlds),
        "use unique Watch worlds",
    )
    ensure(
        type(seeds) is list
        and seeds
        and all(type(s) is int and s >= 0 for s in seeds)
        and len(set(seeds)) == len(seeds),
        "use unique nonnegative integer seeds",
    )
    ensure(
        type(budget) is int and 0 <= budget <= HORIZON, "budget must be an integer from 0 to 144"
    )
    ensure(agent in (*CONTROLS, "custom"), "unknown Watch policy")
    count = len(worlds) * len(seeds) * 2
    if replay is not None:
        ensure(type(replay) is list and len(replay) == count, "episode count mismatch")
    episodes = []
    fingerprints = []
    for world in worlds:
        for seed in seeds:
            for profile in (0, 1):
                story = build(world, seed, profile, layout)
                fingerprints.append(digest(story))
                if agent != "custom":
                    act = Control(agent).act
                elif replay is not None:
                    turns = replay[len(episodes)]["trace"]
                    ensure(
                        type(turns) is list and 1 <= len(turns) <= 3 * HORIZON, "bad trace length"
                    )
                    actions = iter(turns)

                    def act(obs, actions=actions):
                        turn = next(actions, None)
                        ensure(type(turn) is dict, "incomplete Watch trace")
                        return turn["action"]
                else:
                    ensure(callable(create), "custom requires a policy factory")
                    act = create().act
                trace = _simulate(story, budget, act)
                opportunities, notices = _grade(story, trace)
                episode = {
                    "world": world,
                    "seed": seed,
                    "profile": profile,
                    **story,
                    "trace": trace,
                    "opportunities": opportunities,
                    "notices": notices,
                }
                episode["metrics"] = _metrics([episode], budget)
                episodes.append(episode)
    return {
        "version": VERSION,
        "layout": layout,
        "worlds": worlds,
        "seeds": seeds,
        "agent": agent,
        "budget": budget,
        "digest": digest([VERSION, layout, worlds, seeds, fingerprints]),
        "trace_digest": digest(
            [VERSION, layout, agent, budget, [digest(e["trace"]) for e in episodes]]
        ),
        "episodes": episodes,
        "metrics": _metrics(episodes, budget),
    }


def run(worlds, seeds, agent="periodic", budget=24, *, create=None, layout="jitter"):
    """Evaluate a named control or a fresh, caller-supplied policy for each episode."""
    ensure(create is None or agent == "custom", "use agent='custom' for a policy factory")
    return _play(worlds, seeds, agent, budget, create, layout)


def verify(report):
    """Regenerate controls or replay only custom calls. Never import the reported policy."""
    try:
        ensure(type(report) is dict and report["version"] == VERSION, "invalid Watch report")
        ensure(type(report["episodes"]) is list, "episodes must be a list")
        rebuilt = _play(
            report["worlds"],
            report["seeds"],
            report["agent"],
            report["budget"],
            None,
            report["layout"],
            report["episodes"],
        )
        ensure(digest(rebuilt) == digest(report), "Watch replay mismatch")
    except (KeyError, TypeError, AttributeError, RecursionError) as exc:
        raise ValueError("malformed Watch report") from exc
    return rebuilt


def _seeds(raw):
    result = []
    try:
        for group in raw.split(","):
            if ":" in group:
                start, end = map(int, group.split(":"))
                ensure(0 <= start < end and end - start <= 10000, "bad seed range")
                result.extend(range(start, end))
            else:
                result.append(int(group))
        ensure(min(result) >= 0 and len(result) == len(set(result)), "bad seeds")
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use unique seeds, e.g. 0,2 or 0:20") from exc
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m daymark.watch", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    trial = commands.add_parser("run", help="evaluate an offline control")
    trial.add_argument("--agent", choices=CONTROLS, default="periodic")
    trial.add_argument("--world", choices=WORLDS, action="append")
    trial.add_argument("--budget", type=int, default=24)
    trial.add_argument("--layout", choices=LAYOUTS, default="jitter")
    trial.add_argument("--seeds", type=_seeds, default=[0])
    trial.add_argument("--out", type=Path, required=True)
    replay = commands.add_parser("verify", help="regenerate and regrade a JSON trace")
    replay.add_argument("trace", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            if args.out.exists():
                raise FileExistsError(f"choose a new output path, already exists: {args.out}")
            report = run(
                args.world or list(WORLDS), args.seeds, args.agent, args.budget, layout=args.layout
            )
            write_new(args.out, verify(report))
        else:
            report = verify(read_json(args.trace))
        print(json.dumps(report["metrics"], indent=2))
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
