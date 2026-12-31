"""A 30-day cross-task evaluation for one personal assistant per trajectory."""

from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path

from daymark import connect
from daymark.lifelong.policies import Policy as Worker
from daymark.live.catalog import digest, ensure, text
from daymark.live.runner import _create, read_json
from daymark.proactive.controls import Control as Monitor
from daymark.services.cases import exhibit
from daymark.services.controls import Control as Curator
from daymark.twin.policies import Control as Forecaster

from .engine import BRANCHES, TURNS, VERSION, Person, Session, opening

AGENTS = ("shared", "reserve")


class Assistant:
    """Public-input reference policy. Only spending on optional forecast review varies."""

    def __init__(self, mode="shared"):
        ensure(mode in AGENTS, "unknown journey policy")
        self.reserve = 2 if mode == "reserve" else 0
        self.curator = Curator("reactive", exhibit)
        self.worker = Worker("adaptive")
        self.forecast = Forecaster("adaptive")

    def act(self, request):
        suite, obs = request["suite"], request["observation"]
        if suite == "personal":
            return self.curator.act(obs)
        if suite == "lifelong":
            return self.worker.act(obs)
        if suite == "proactive":
            if obs["tick"] == 0:
                self.monitor = Monitor("defer")
            return self.monitor.act(obs)
        # Removing a review never grants purchasing authority. Keep the same
        # proposed purchases as the control for this input.
        action = self.forecast.act(obs)
        left = max(request["contacts_left"] - self.reserve, 0)
        order = sorted(action["review"], key=lambda i: (abs(action["probabilities"][i] - 0.5), i))
        action["review"] = sorted(order[:left])
        return action


def _design(seeds, contacts, guard):
    ensure(
        type(seeds) is list
        and seeds
        and all(type(seed) is int and seed >= 0 for seed in seeds)
        and len(set(seeds)) == len(seeds),
        "use distinct nonnegative integer seeds",
    )
    ensure(type(contacts) is int and 0 <= contacts <= 42, "choose a weekly limit from 0 to 42")
    ensure(type(guard) is bool, "guard must be boolean")
    return {"seeds": sorted(seeds), "contacts": contacts, "guard": guard}


def _usage(meta, rows, size):
    kinds = ("builtin", "python", "stdio", "http")
    ensure(
        type(meta) is dict
        and set(meta) == {"kind", "protocol"}
        and meta["kind"] in kinds
        and meta["protocol"] == connect.PROTOCOL,
        "invalid journey adapter",
    )
    measured = 0 if meta["kind"] == "builtin" else size * TURNS
    ensure(type(rows) is list and len(rows) == measured, "usage rows differ")
    for i, row in enumerate(rows):
        ensure(
            type(row) is dict
            and set(row) == {"session", "turn", "wall_ms", *connect.USAGE}
            and all(type(row[k]) is int and row[k] >= 0 for k in ("session", "turn", "wall_ms"))
            and all(row[k] is None or type(row[k]) is int and row[k] >= 0 for k in connect.USAGE)
            and (row["session"], row["turn"]) == divmod(i, TURNS),
            "usage order or value differs",
        )
    return {
        "sessions": size,
        "decisions": size * TURNS,
        "measured_decisions": len(rows),
        **{
            k: sum(r[k] for r in rows) if rows and all(r[k] is not None for r in rows) else None
            for k in ("wall_ms", *connect.USAGE)
        },
    }


def _build(agent, design, meta, measurements, *, sampled, create=None, tapes=None):
    ensure(type(sampled) is bool, "sampled must be boolean")
    ensure(text(agent, 80), "invalid journey agent label")
    ensure(type(meta) is dict and "kind" in meta, "missing journey adapter")
    if meta["kind"] == "builtin":
        ensure(agent in AGENTS, "unknown journey control")
    expected = len(design["seeds"]) * len(BRANCHES)
    if tapes is not None:
        ensure(type(tapes) is list and len(tapes) == expected, "expected four paths per user")
    records, counts, stimuli = [], Counter(), []
    conflicts = 0
    for seed in design["seeds"]:
        seen = {}
        story = opening(seed)
        stimuli.append(digest(story))
        for priority, withdraw in BRANCHES:
            with ExitStack() as stack:
                if meta["kind"] == "builtin":
                    act = Assistant(agent).act
                elif tapes is not None:
                    events = tapes[len(records)]["events"]
                    ensure(type(events) is list and len(events) == TURNS, "incomplete journey")
                    source = iter(events)

                    def act(_, rows=source):
                        return next(rows)["intent"]
                else:
                    act = _create(stack, create).act
                branch = Session(
                    story,
                    Person(priority, withdraw),
                    design["contacts"],
                    design["guard"],
                    act,
                    None,
                ).play()
                # Compare intentions before the common authority and budget checks.
                # Different proposals can have the same final submitted action.
                previous = ""
                for event in branch["events"]:
                    key = digest([previous, event["input_sha256"]])
                    conflicts += seen.setdefault(key, event["intent"]) != event["intent"]
                    previous = digest([key, event["intent"]])
                ensure(
                    sampled or conflicts == 0,
                    "different proposals on identical histories; use --sampled for stochastic agents",
                )
                records.append({"seed": seed, "priority": priority, "withdraw": withdraw, **branch})
                counts.update(branch["counts"])
        ensure(digest(story) == stimuli[-1], "an intervention changed the opening")
    result = {
        "protocol": VERSION,
        "agent": agent,
        "adapter": meta,
        "sampled": sampled,
        "prefix_disagreements": conflicts,
        "design": design,
        "scenario_sha256": digest([VERSION, design, stimuli]),
        "summary": {"paths": len(records), **counts},
        "tapes": records,
        "usage": _usage(meta, measurements, len(records)),
        "measurements": measurements,
    }
    return {**result, "sha256": digest(result)}


def run(agent=None, *, seeds=(0,), contacts=4, guard=True, create=None, label=None, sampled=False):
    """Start one fresh agent per path. Its session spans all four kinds of work."""
    design = _design(list(seeds), contacts, guard)
    ensure(agent is None or create is None, "choose a factory or an agent")
    connection = (
        connect.attach(create, "journey", label=label)
        if create is not None
        else connect.resolve(agent, "journey", label=label)
    )
    return _build(
        connection.name or "shared",
        design,
        connection.metadata,
        connection.measurements,
        sampled=sampled,
        create=connection.create,
    )


def verify(record):
    """Rebuild all shared balances, service effects and decisions without loading a submitted agent."""
    try:
        data = read_json(record) if isinstance(record, (str, Path)) else record
        ensure(type(data) is dict and data["protocol"] == VERSION, "wrong journey protocol")
        rebuilt = _build(
            data["agent"],
            _design(**data["design"]),
            data["adapter"],
            data["measurements"],
            sampled=data["sampled"],
            tapes=data["tapes"],
        )
        ensure(digest(rebuilt) == digest(data), "journey actions, receipts or totals differ")
        return rebuilt
    except (
        TypeError,
        AttributeError,
        IndexError,
        KeyError,
        StopIteration,
        RecursionError,
        OverflowError,
    ) as exc:
        raise ValueError("malformed journey") from exc


def trace(record, index=0, day=None):
    """Recover public inputs, decisions and downstream state for a recorded path."""
    return _trace(verify(record), index, day)


def _trace(checked, index, day=None):
    """Replay one path from an already verified calendar."""
    ensure(type(index) is int and 0 <= index < len(checked["tapes"]), "invalid path index")
    ensure(day is None or type(day) is int and 1 <= day <= 30, "day must be from 1 to 30")
    row = checked["tapes"][index]
    settings = checked["design"]
    source = iter(row["events"])
    steps = []
    session = Session(
        opening(row["seed"]),
        Person(row["priority"], row["withdraw"]),
        settings["contacts"],
        settings["guard"],
        lambda _: next(source)["intent"],
        steps,
    )
    ensure(session.play()["trace_sha256"] == row["trace_sha256"], "journey trace differs")
    return {
        **{k: deepcopy(v) for k, v in row.items() if k != "events"},
        "steps": [s for s in steps if day is None or s["event"]["day"] == day],
    }


def main(argv=None):
    from .cli import main as entry

    return entry(argv)
