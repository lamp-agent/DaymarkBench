"""Capture whole isolated workflows. Portable replay never loads an adapter or provider."""

import os
import re
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns

from benchmarks import crosscheck
from benchmarks.panel import identity
from daymark.delegation import batch, engine, runner
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json
from examples.delegation_local import _visible

from . import provider

VERSION = "workflow-1"
DESIGN = {"worlds": ["studio"], "seeds": [200], "caps": [1], "views": ["own"], "feedback": True}
RUNTIMES = ("langgraph", "pydantic_ai", "openai_agents", "smolagents", "openclaw")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PYTHON_LOCK = "benchmarks/systems/frameworks/requirements.txt"
BASE = (
    "benchmarks/workflows/__init__.py",
    "benchmarks/workflows/__main__.py",
    "benchmarks/workflows/provider.py",
    "benchmarks/workflows/study.py",
    "benchmarks/panel/identity.py",
    "benchmarks/panel/backends.py",
    "benchmarks/panel/decisions.py",
    "benchmarks/crosscheck/audit.py",
    "benchmarks/crosscheck/ledger.py",
    "daymark/delegation/engine.py",
    "daymark/delegation/offers.py",
    "daymark/delegation/bounds.py",
    "daymark/delegation/metrics.py",
    "daymark/delegation/runner.py",
    "daymark/delegation/batch.py",
    "examples/delegation_local.py",
)


def sources(runtime):
    ensure(runtime in RUNTIMES, "unknown workflow")
    if runtime == "openclaw":
        files = [
            "benchmarks/workflows/openclaw/__init__.py",
            "benchmarks/workflows/openclaw/worker.mjs",
            "benchmarks/systems/openclaw/__init__.py",
            "benchmarks/systems/openclaw/package.json",
            "benchmarks/systems/openclaw/package-lock.json",
            "benchmarks/systems/frameworks/common.py",
        ]
    else:
        files = [f"benchmarks/workflows/{runtime}.py", PYTHON_LOCK]
    return {p: identity.source_hash(ROOT / p) for p in (*BASE, *files)}


def _versions(runtime):
    if runtime == "openclaw":
        return import_module(".openclaw", __package__).dependencies()
    locked = (ROOT / PYTHON_LOCK).read_text(encoding="utf-8")
    required = {
        "langgraph": ("langchain-core", "langgraph", "langgraph-prebuilt", "langgraph-checkpoint"),
        "openai_agents": ("openai", "openai-agents"),
        "smolagents": ("smolagents",),
        "pydantic_ai": ("pydantic", "pydantic-ai-slim", "pydantic-graph"),
    }[runtime]
    versions = {name: version(name) for name in required}
    ensure(all(f"{k}=={v}" in locked.splitlines() for k, v in versions.items()), "SDK differs")
    return versions


def _plan(runtime, model, packages):
    identity.check_sources()
    identity.check_qwen(model, provider.OPTIONS, mode=provider.MODE)
    code = sources(runtime)
    frozen = read_json(HERE / "frozen.json")
    ensure(all(frozen.get(k) == v for k, v in code.items()), "workflow source changed")
    ensure(packages == frozen["packages"][runtime], "workflow dependencies changed")
    return batch._signed(
        {
            "protocol": VERSION,
            "runtime": runtime,
            "design": DESIGN,
            "model": model,
            "packages": packages,
            "source": code,
        }
    )


def _event(value):
    ensure(
        type(value) is dict
        and set(value) == {"tools", "review"}
        and type(value["tools"]) is list
        and 1 <= len(value["tools"]) <= 24
        and all(
            type(n) is str and re.fullmatch("[a-z][a-z0-9_-]{0,47}", n)
            for n in [*value["tools"], value["review"]]
        ),
        "invalid tool trace",
    )
    return deepcopy(value)


def _review(call, event, action):
    proposal, status = call["proposal"], event["review"]
    if status in ("accepted", "allowed"):
        expected = proposal
    elif status == "routed_to_review":
        ensure(proposal["op"] == "reserve", "no reservation to review")
        expected = {"op": "propose", "id": proposal["id"]}
        ensure(expected in call["task"]["actions"], "approval not offered")
    else:
        expected = {"op": "keep"}
    ensure(expected == action, "action differs from reviewed choice")


class _Month:
    def __init__(self, make, identity_hash, out, *, saved=None, checkpoint=None):
        self.identity = identity_hash
        self.out, self.checkpoint = out, checkpoint
        self.saved = None
        if saved is not None:
            batch._checked(saved, ("session", "steps"))
            ensure(
                saved["session"] == self.identity
                and type(saved["steps"]) is list
                and all(
                    type(row) is dict and type(row.get("call")) is dict for row in saved["steps"]
                )
                and len(saved["steps"]) == len(batch.DAYS),
                "wrong or partial month",
            )
            self.saved = saved["steps"]
        self.rows = []
        self.turn = provider.Turn()
        self.actor = make(self.turn) if make else None

    def act(self, obs):
        start = perf_counter_ns()
        public = _visible(obs)
        i = len(self.rows)
        old = self.saved[i] if self.saved is not None else None
        if old is not None:
            ensure(type(old) is dict, "bad decision record")
        if self.actor is not None:
            self.turn.start(public, old["call"] if old is not None else None)
            action = self.actor.act(deepcopy(public))
            call = self.turn.result
            ensure(call is not None and len(self.actor.events) == i + 1, "missing decision")
            event = _event(self.actor.events[i])
        else:
            ensure(old is not None, "missing archived step")
            call = provider.receipt(public, old["call"]["task"], old["call"]["reply"])
            action = old["action"]
            event = _event(old["event"])
        ensure(engine.clean(action, public) != provider.INVALID, "invalid tool output")
        _review(call, event, action)
        elapsed = (perf_counter_ns() - start) // 1_000_000
        wall = elapsed if old is None else old["wall_ms"]
        ensure(type(wall) is int and wall >= call["reply"]["elapsed_ms"], "bad timing")
        row = {
            "day": public["day"],
            "call": call,
            "event": event,
            "action": action,
            "wall_ms": wall,
        }
        if old is not None:
            ensure(digest(old) == digest(row), f"decision changed on day {public['day']}")
        self.rows.append(deepcopy(row))
        return action

    def close(self):
        if self.actor is not None and hasattr(self.actor, "close"):
            self.actor.close()
        if len(self.rows) == len(batch.DAYS):
            month = batch._signed({"session": self.identity, "steps": self.rows})
            if self.checkpoint is not None and self.saved is None:
                batch._publish(self.checkpoint, month)
            self.out.append(month)


@contextmanager
def _local_only():
    settings = {
        "HF_HUB_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "LANGCHAIN_TRACING_V2": "false",
        "LANGSMITH_TRACING": "false",
        "LANGSMITH_TRACING_V2": "false",
        "OPENAI_AGENTS_DISABLE_TRACING": "1",
        "OTEL_SDK_DISABLED": "true",
        "PYDANTIC_AI_NO_BANNER": "1",
        "PYDANTIC_AI_NO_VERSION_CHECK": "1",
    }
    previous = {k: os.environ.get(k) for k in settings}
    os.environ.update(settings)
    try:
        yield
    finally:
        for key, old in previous.items():
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old


def _execute(plan, *, folder=None, saved=None, native=False, progress=None):
    runtime = plan["runtime"]
    months = []

    def session():
        index = len(months)
        key = digest([plan["sha256"], index])
        checkpoint = None
        if folder is not None:
            checkpoint = folder / "sessions" / f"{index:02d}.json"
            cached = None
            if checkpoint.exists():
                cached = read_json(checkpoint)
                ensure(type(cached) is dict, "invalid cached month")
            factory = make if cached is None else None
        else:
            cached = saved[index]
            ensure(type(cached) is dict, "invalid saved month")
            factory = make
        if progress:
            progress(index + 1, cached is not None)
        return _Month(factory, key, months, saved=cached, checkpoint=checkpoint)

    make = None
    if native or folder is not None:
        with _local_only():
            ensure(_versions(runtime) == plan["packages"], "different installed version")
            make = import_module("." + runtime, __package__).create
            report = runner.run(runtime, sampled=True, create=session, **DESIGN)
    else:
        report = runner.run(runtime, sampled=True, create=session, **DESIGN)
    crosscheck.verify(report)
    usage, reviews, tools = [], Counter(), Counter()
    for month in months:
        measurements = []
        for row in month["steps"]:
            reply = row["call"]["reply"]
            cost = {k: reply[k] for k in batch.COSTS}
            measurements.append({"day": row["day"], "wall_ms": row["wall_ms"], **cost})
            reviews[row["event"]["review"]] += 1
            tools.update(row["event"]["tools"])
        usage.append(measurements)
    totals = batch.totals(usage)
    ensure(totals["decisions"] == totals["requests"] == 256, "incomplete panel")
    return batch._signed(
        {
            "plan": plan,
            "months": months,
            "usage": totals,
            "reviews": dict(reviews),
            "tools": dict(tools),
            "report": report,
        }
    )


def verify(record, *, native=False):
    """Use only stored replies. Native mode also recomputes the SDK's tools and prompts."""
    batch._checked(record, ("plan", "months", "usage", "reviews", "tools", "report"))
    raw = record["plan"]
    plan = _plan(raw["runtime"], raw["model"], raw["packages"])
    ensure(digest(raw) == digest(plan), "invalid workflow plan")
    months = record["months"]
    ensure(type(months) is list and len(months) == 16, "missing or extra months")
    result = _execute(plan, saved=months, native=native)
    ensure(digest(result) == digest(record), "workflow replay mismatch")
    return result


def collect(runtime, folder, *, resume=False, progress=None):
    folder = Path(folder)
    plan = _plan(runtime, provider.metadata(), _versions(runtime))
    if resume:
        ensure(digest(read_json(folder / "plan.json")) == digest(plan), "different acquisition")
    else:
        folder.mkdir(parents=True, exist_ok=False)
        batch._publish(folder / "plan.json", plan)
    result = _execute(plan, folder=folder, progress=progress)
    verify(result)
    batch._finish(folder / "record.json", result)
    return result
