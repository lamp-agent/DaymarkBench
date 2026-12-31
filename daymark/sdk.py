"""Portable evaluation records for Daymark's core suites and companion tasks.

Only evaluate() accepts an agent specification. All other entry points operate on data.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from copy import deepcopy
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from types import ModuleType

from . import connect
from .live.catalog import digest, ensure
from .live.runner import read_json, write_new

PROTOCOL = "daymark-evaluation-2"
SUITES = connect.SUITES
CORE = SUITES[:4]
_OPTIONS = {
    "personal": ("cases", "checks", "contacts"),
    "proactive": ("signals", "profiles", "checks", "contacts"),
    "lifelong": ("days", "slots", "session"),
    "twin": ("views", "cap"),
    "delegation": ("worlds", "views", "caps", "feedback"),
    "holdout": ("view", "split"),
    "journey": ("contacts", "guard"),
}
_TASKS = {
    "personal": ("services", "services-1", "reactive", "safe", "months"),
    "proactive": ("proactive", "proactive-1", "cue", "resolved", "opportunities"),
    "lifelong": ("lifelong", "lifelong-1", "adaptive", "passed", "decisions"),
    "twin": ("twin", "twin-1", "adaptive", "correct", "n"),
    "delegation": ("delegation.runner", "delegation-1", "patient", "safe", "n"),
    "holdout": ("holdout", "holdout-1", "constraints", "checkpoint_and_release", "paths"),
    "journey": ("journey", "journey-1", "shared", "resolved", "opportunities"),
}


@dataclass(frozen=True)
class Suite:
    """The public contract for one task family."""

    name: str
    protocol: str
    default_agent: str
    primary: str
    denominator: str
    options: tuple[str, ...]

    @property
    def engine(self) -> ModuleType:
        return import_module(f"daymark.{_TASKS[self.name][0]}")

    def controls(self) -> tuple[str, ...]:
        if self.name in ("lifelong", "delegation", "holdout"):
            policies = import_module(f"daymark.{self.name}.policies")
            return tuple(policies.NAMES)
        if self.name == "personal":
            from .services.controls import AGENTS

            return tuple(AGENTS)
        return tuple(self.engine.AGENTS)


def suite(name: str) -> Suite:
    ensure(type(name) is str and name in SUITES, f"expected one of {', '.join(SUITES)}")
    _, protocol, default_agent, primary, denominator = _TASKS[name]
    return Suite(name, protocol, default_agent, primary, denominator, _OPTIONS[name])


def _design(name, run):
    if name == "holdout":
        return {k: run[k] for k in ("split", "seeds", "view")}
    return run["design"]


def _sampling(name, run):
    if name == "lifelong":
        return run["design"]["sampled"]
    return run.get("sampled")


def _outline(name, run):
    if name == "delegation":
        cells = run["summary"]
        if len(cells) == 1:
            return cells[0]
        # A branch in two budgets is counted twice. Retain the underlying cells in the run.
        return {
            "condition_cells": len(cells),
            **{
                key: sum(cell[key] for cell in cells)
                for key in cells[0]
                if key not in ("cap", "view")
            },
        }
    return run["metrics" if name == "holdout" else "summary"]


def _dimensions(name, run):
    tapes = run["records" if name == "holdout" else "tapes"]
    n = len(tapes)
    ensure(n > 0, "empty run")
    if name == "journey":
        return n, len(tapes[0]["events"])
    width = 1 if name == "twin" else len(tapes[0]["actions"])
    if name == "lifelong" and run["design"]["session"] == "decision":
        return n * width, 1
    return n, width


def _costs(name, run, metadata, rows):
    ensure(
        type(metadata) is dict
        and set(metadata) == {"kind", "protocol"}
        and metadata["protocol"] == connect.PROTOCOL
        and metadata["kind"] in ("builtin", "python", "http", "stdio", "recording"),
        "invalid public adapter metadata",
    )
    n, width = _dimensions(name, run)
    measured = metadata["kind"] not in ("builtin", "recording")
    ensure(
        type(rows) is list and len(rows) == (n * width if measured else 0), "usage count differs"
    )
    for i, row in enumerate(rows):
        ensure(
            type(row) is dict
            and set(row) == {"session", "turn", "wall_ms", *connect.USAGE}
            and all(type(row[k]) is int and row[k] >= 0 for k in ("session", "turn", "wall_ms"))
            and all(row[k] is None or type(row[k]) is int and row[k] >= 0 for k in connect.USAGE)
            and (row["session"], row["turn"]) == divmod(i, width),
            "invalid usage row or broken session order",
        )
    return {
        "sessions": n,
        "decisions": n * width,
        "measured_decisions": len(rows),
        **{
            k: sum(r[k] for r in rows) if rows and all(r[k] is not None for r in rows) else None
            for k in ("wall_ms", *connect.USAGE)
        },
    }


def _package(spec, run, metadata, measurements):
    ensure(run["protocol"] == spec.protocol, "engine version differs")
    if metadata.get("kind") == "builtin":
        ensure(run["agent"] in spec.controls(), "unknown control in report")
    design = _design(spec.name, run)
    summary = _outline(spec.name, run)
    sampled = _sampling(spec.name, run)
    scenario = run.get("digest", run.get("design_sha256"))
    if spec.name == "journey":
        # The native calendar carries its own measurements and session boundaries.
        ensure(
            digest([metadata, measurements]) == digest([run["adapter"], run["measurements"]]),
            "journey adapter or measurements differ",
        )
        scenario = run["scenario_sha256"]
    identity = digest([spec.protocol, scenario, design, sampled])
    body = {
        "protocol": PROTOCOL,
        "suite": spec.name,
        "agent": run["agent"],
        "adapter": metadata,
        "design": deepcopy(design),
        "scenario_sha256": identity,
        "sampled": sampled,
        "summary": deepcopy(summary),
        "usage": _costs(spec.name, run, metadata, measurements),
        "measurements": measurements,
        "run": run,
    }
    return {**body, "sha256": digest(body)}


def evaluate(
    suite: str = "personal",
    agent: str | Path | None = None,
    *,
    seeds: Iterable[int] = (0,),
    create: Callable | None = None,
    label: str | None = None,
    sampled: bool = False,
    **options,
) -> dict:
    """Run a control or a trusted, fresh session factory. All seeds are explicit."""
    spec = _suite(suite)
    unexpected = sorted(set(options) - set(spec.options))
    ensure(not unexpected, f"unsupported options for {suite}: {', '.join(unexpected)}")
    ensure(type(sampled) is bool, "sampled must be a boolean")
    ensure(agent is None or create is None, "supply agent or create, not both")
    config = deepcopy(options)
    if suite == "delegation":
        config = {"worlds": ["pickup", "studio"], "views": ["own"], "caps": [1], **config}
    if suite == "holdout":
        ensure(not sampled, "holdout records prefix disagreements on every run")
    else:
        config["sampled"] = sampled
    if suite == "journey":
        # The native runner owns the connection. A second wrapper would charge every turn twice.
        run = spec.engine.run(agent, seeds=list(seeds), create=create, label=label, **config)
        return _package(spec, run, run["adapter"], run["measurements"])
    connection = (
        connect.attach(create, suite, label=label)
        if create is not None
        else connect.resolve(agent, suite, label=label)
    )
    name = connection.name or spec.default_agent
    if connection.create is None:
        ensure(name in spec.controls(), f"unknown {suite} control: {name}")
    run = spec.engine.run(name, seeds=list(seeds), create=connection.create, **config)
    return _package(spec, run, connection.metadata, connection.measurements)


# Keep the public keyword 'suite' on evaluate while using the same registry everywhere.
_suite = suite


def provenance(data):
    """Describe evidence carried by an already verified record."""
    repair = data["run"].get("last_action_repair")
    if repair is not None:
        return {"kind": "last_action_repair", "source_sha256": repair["source_sha256"]}
    if data["adapter"]["kind"] == "builtin":
        return {"kind": "reference_control"}
    return {"kind": "recorded_actions"}


def _control(spec, run):
    """A claimed built-in must match the installed control. Never resolve a user entry point."""
    allowed = spec.controls()
    ensure(run["agent"] in allowed, "unknown reference control")
    name = allowed[allowed.index(run["agent"])]
    settings = deepcopy(_design(spec.name, run))
    if spec.name not in ("holdout", "lifelong"):
        settings["sampled"] = run["sampled"]
    reference = spec.engine.run(name, **settings)
    ensure(digest(reference) == digest(run), "claimed reference control differs from playback")


def _check(data):
    ensure(type(data) is dict, "expected a JSON report object")
    if data.get("protocol") == PROTOCOL:
        spec = suite(data["suite"])
        run = data["run"]
        ensure(type(data.get("adapter")) is dict, "bad adapter")
        checked = spec.engine.verify(run)
        rebuilt = _package(spec, run, data["adapter"], data["measurements"])
        ensure(digest(data) == digest(rebuilt), "evaluation differs from the verified recording")
        # Native Journey verification already re-executes the recorded built-in.
        if data["adapter"]["kind"] == "builtin" and spec.name != "journey":
            _control(spec, run)
    else:
        name = next((k for k, v in _TASKS.items() if v[1] == data.get("protocol")), None)
        ensure(name is not None, "unrecognized evaluation protocol")
        spec = suite(name)
        checked = spec.engine.verify(data)
        if name == "journey":
            rebuilt = _package(spec, checked, checked["adapter"], checked["measurements"])
        else:
            rebuilt = _package(spec, data, {"protocol": connect.PROTOCOL, "kind": "recording"}, [])
    return rebuilt, checked


def _verified(report):
    try:
        data = read_json(report) if isinstance(report, (str, Path)) else report
        return _check(data)
    except (TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError) as exc:
        raise ValueError("malformed evaluation record") from exc


def verify(report: dict | str | Path) -> dict:
    """Recompute simulation and accounting. Never load a recorded agent."""
    return _verified(report)[0]


def trace(report: dict | str | Path, index: int = 0) -> dict:
    """Return one replayed path with its public inputs and evaluator-only state."""
    result, checked = _verified(report)
    name = result["suite"]
    if name == "journey":
        return suite(name).engine._trace(checked, index)
    if name == "delegation":
        episodes = checked["episodes"]
        ensure(type(index) is int and 0 <= index < len(episodes), "tape index out of range")
        return episodes[index]
    return suite(name).engine.trace(result["run"], index)


def save(report: dict, path: str | Path) -> None:
    """Write only verified data, always to a fresh path."""
    write_new(path, verify(report))


def compare(before: dict | str | Path, after: dict | str | Path) -> dict:
    """Compare matched trajectories, keeping fixes, losses and new violations separate."""
    from .paired import contrast

    left, a = _verified(before)
    right, b = _verified(after)
    ensure(
        left["suite"] == right["suite"] and left["scenario_sha256"] == right["scenario_sha256"],
        "match the suite, data, budget, view, horizon and sampling mode before comparing",
    )
    return contrast(left, right, a, b)


def report(record: dict | str | Path, *, lang: str = "en") -> str:
    """Produce a standalone offline review page for an existing evaluation."""
    from .report import render

    return render(record, lang=lang)
