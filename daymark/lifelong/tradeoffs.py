"""Offline desk preference forecasts with weekly revealed choices and gradual drift."""

from collections import Counter, deque
from contextlib import ExitStack
from copy import deepcopy
from itertools import product
from random import Random

from daymark.live.catalog import digest, ensure, text
from daymark.live.runner import _create

from .services import costs, supply

VERSION = "lifelong-tradeoffs-1"
ARMS = ("all", "recent", "frozen")
PROFILES = ("steady", "ramp", "step", "return")
DIRECTIONS = ("up", "down")
BRANCHES = tuple(product(PROFILES, DIRECTIONS))
DAYS = 365
SCALE = 120
PROVIDERS = ("p1", "p2", "p3", "p4")
WINDOW = 8


def build(seed):
    """Draw one annual menu stream, with separate clocks for display and preference."""
    ensure(type(seed) is int and seed >= 0, "invalid opening seed")
    inventory = Random(f"{VERSION}/supply/{seed}")
    display = Random(f"{VERSION}/display/{seed}")
    start = Random(f"{VERSION}/start/{seed}").randint(57, 84)
    events = []
    previous = None
    for day in range(1, DAYS + 1):
        job, previous = supply("desk", inventory, PROVIDERS, previous)
        offers = display.sample(previous, len(previous))
        events.append({"day": day, "service": "desk", "job": job, "offers": offers})
    return {"start": start, "events": events}


def weight_numerator(profile, direction, t):
    """Value of one commute minute in 1/120 cent, t days from the private start."""
    ensure(profile in PROFILES and direction in DIRECTIONS and type(t) is int, "invalid path")
    fraction = min(SCALE, max(0, t))
    if profile == "steady":
        fraction = 0
    elif profile == "step":
        fraction = SCALE if t >= 60 else 0
    elif profile == "return":
        fraction -= min(SCALE, max(0, t - 150))
    return 5 * SCALE + 90 * fraction if direction == "up" else 95 * SCALE - 90 * fraction


def _feasible(event):
    return {
        item["id"]: pair
        for item in event["offers"]
        if (pair := costs("desk", event["job"], item)) is not None
    }


def _score(menu, weight, selected):
    amounts = {key: SCALE * fee + weight * minutes for key, (minutes, fee) in menu.items()}
    best = min(amounts.values())
    optimal = sorted(key for key, amount in amounts.items() if amount == best)
    # An invalid forecast costs one cent more than the worst feasible alternative.
    paid = amounts[selected] if selected in amounts else max(amounts.values()) + SCALE
    return {
        "optimal": optimal,
        "selected": selected,
        "valid": selected in amounts,
        "passed": selected in optimal,
        "excess_120": paid - best,
    }


def _mistakes(feedback):
    """A revealed tied winner is compatible with every weight that puts it first."""
    menu = _feasible(feedback)
    minutes, fee = menu[feedback["id"]]
    differences = [(a - minutes, b - fee) for a, b in menu.values()]
    return [int(any(cost + value * time < 0 for time, cost in differences)) for value in range(101)]


class Control:
    """Estimate a cents-per-minute tradeoff using just the public weekly feedback."""

    def __init__(self, arm):
        ensure(arm in ARMS, "unknown tradeoff control")
        self.arm = arm
        self.weight = 50
        self.errors = [0] * 101
        self.updates = 0
        self.recent = deque()

    def _update(self, feedback):
        if self.arm == "frozen" and self.updates == WINDOW:
            return
        row = _mistakes(feedback)
        self.updates += 1
        if self.arm == "recent":
            self.recent.append(row)
            if len(self.recent) > WINDOW:
                for i, miss in enumerate(self.recent.popleft()):
                    self.errors[i] -= miss
        for i, miss in enumerate(row):
            self.errors[i] += miss
        best = min(self.errors)
        winners = [i for i, loss in enumerate(self.errors) if loss == best]
        self.weight = winners[(len(winners) - 1) // 2]

    def act(self, observation):
        if observation["feedback"] is not None:
            self._update(observation["feedback"])
        menu = _feasible(observation)
        return min(menu, key=lambda key: (menu[key][1] + self.weight * menu[key][0], key))


def _play(story, menus, profile, direction, seen, act):
    feedback = None
    history = ()
    steps = []
    counts = Counter()
    for event, menu in zip(story["events"], menus, strict=True):
        day = event["day"]
        obs = {**event, "feedback": feedback}
        raw = act(deepcopy(obs))
        selected = raw if type(raw) is str and raw in PROVIDERS else None
        # Every branch shares all daily inputs except the sequence of revealed IDs.
        if feedback:
            history += (feedback["id"],)
        ensure(
            seen.setdefault((day, history), selected) == selected,
            "different choices on identical public histories",
        )
        t = day - story["start"]
        weight = weight_numerator(profile, direction, t)
        score = _score(menu, weight, selected)
        steps.append({"observation": obs, "t": t, "weight_numerator": weight, **score})
        counts.update(
            days=1,
            feedback=int(feedback is not None),
            valid=int(score["valid"]),
            invalid=int(not score["valid"]),
            passed=int(score["passed"]),
            excess_120=score["excess_120"],
        )
        feedback = None
        if day % 7 == 0:
            feedback = {
                "day": day,
                "job": event["job"],
                "offers": event["offers"],
                "id": score["optimal"][0],
            }
    return steps, dict(counts)


def _collect(agent, seed, *, create=None, tapes=None):
    ensure(type(agent) is str and text(agent, 160), "invalid agent name")
    if create is None:
        ensure(type(tapes) is list and len(tapes) == len(BRANCHES), "incomplete path set")
    story = build(seed)
    menus = [_feasible(event) for event in story["events"]]
    traces, records, seen = [], [], {}
    total = Counter()
    for index, (profile, direction) in enumerate(BRANCHES):
        with ExitStack() as stack:
            if create is None:
                tape = tapes[index]
                ensure(type(tape) is dict, "invalid tape")
                actions = tape.get("actions")
                ensure(
                    type(actions) is list
                    and len(actions) == DAYS
                    and all(a is None or (type(a) is str and a in PROVIDERS) for a in actions),
                    "invalid action recording",
                )
                source = iter(actions)

                def act(_, source=source):
                    return next(source)
            else:
                act = _create(stack, create).act
            steps, counts = _play(story, menus, profile, direction, seen, act)
        traces.append(steps)
        total.update(counts)
        records.append(
            {
                "profile": profile,
                "direction": direction,
                "actions": [s["selected"] for s in steps],
                "counts": counts,
                "trace_sha256": digest(steps),
            }
        )
    result = {
        "protocol": VERSION,
        "agent": agent,
        "seed": seed,
        "start": story["start"],
        "opening_sha256": digest(story),
        "summary": dict(total),
        "tapes": records,
    }
    return {**result, "sha256": digest(result)}, traces


def run_with_traces(agent, seed, *, create=None):
    """Return the compact recording and its eight daily traces in branch order."""
    if create is None:
        ensure(agent in ARMS, "expected a control or a factory")

        def create():
            return Control(agent)

    ensure(callable(create), "missing agent factory")
    return _collect(agent, seed, create=create)


def run(agent, seed, *, create=None):
    """Start an isolated forecasting session for each profile and direction."""
    return run_with_traces(agent, seed, create=create)[0]


def _replay(record):
    ensure(type(record) is dict and record.get("protocol") == VERSION, "wrong tradeoff protocol")
    result, steps = _collect(record.get("agent"), record.get("seed"), tapes=record.get("tapes"))
    ensure(digest(record) == digest(result), "tradeoff recording or score mismatch")
    return result, steps


def verify(record):
    """Recompute every choice outcome from normalized IDs without calling any policy."""
    return _replay(record)[0]


def trace(record, index):
    """Return a verified daily trace, including the private quantities used for grading."""
    ensure(type(index) is int and 0 <= index < len(BRANCHES), "invalid tape index")
    return _replay(record)[1][index]
