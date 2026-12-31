"""Run repeated isolated months, checkpoint whole sessions and validate without inference."""

import argparse
import json
import os
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import VERSION, engine, runner
from .offers import WORLDS

BATCH = "delegation-batch-1"
COSTS = ("requests", "input_tokens", "output_tokens", "elapsed_ms")
DAYS = [d for period in engine.DAYS for d in period]


def _publish(path, obj):
    """Never leave a half-written checkpoint at a name that resume will trust."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder) / "complete"
        write_new(tmp, obj)
        os.link(tmp, path)


def _costs(item):
    ensure(type(item) is dict, "expected per-decision usage")
    row = {k: item.get(k) for k in COSTS}
    ensure(all(v is None or type(v) is int and v >= 0 for v in row.values()), "invalid usage")
    return row


def _measurement(rows):
    ensure(type(rows) is list and len(rows) == len(DAYS), "wrong session length")
    for i, row in enumerate(rows):
        ensure(
            type(row) is dict
            and set(row) == {*COSTS, "day", "wall_ms"}
            and type(row["day"]) is int
            and row["day"] == DAYS[i]
            and type(row["wall_ms"]) is int
            and row["wall_ms"] >= 0,
            "bad timing row",
        )
        _costs(row)
    return rows


def totals(months):
    rows = [entry for month in months for entry in _measurement(month)]
    return {
        "decisions": len(rows),
        "wall_ms": sum(r["wall_ms"] for r in rows),
        **{
            k: sum(row[k] for row in rows) if all(row[k] is not None for row in rows) else None
            for k in COSTS
        },
        "missing_usage": sum(any(row[k] is None for k in COSTS) for row in rows),
    }


def _signed(obj):
    return {**obj, "sha256": digest(obj)}


def _checked(obj, fields):
    ensure(type(obj) is dict and set(obj) == {*fields, "sha256"}, "unexpected record fields")
    ensure(obj["sha256"] == digest({k: obj[k] for k in fields}), "bad record digest")
    return obj


class _Month:
    def __init__(self, make, path, identity, measurements):
        self.path, self.identity, self.measurements = path, identity, measurements
        self.actions, self.rows, self.inputs = [], [], []
        self.previous = None
        self.actor = None
        if path.exists():
            data = _checked(read_json(path), ("identity", "actions", "usage", "observations"))
            ensure(
                data["identity"] == identity
                and type(data["actions"]) is list
                and len(data["actions"]) == len(DAYS),
                "different cached month",
            )
            self.previous = data
        else:
            self.actor = make()

    def act(self, obs):
        self.inputs.append(digest(obs))
        if self.previous is not None:
            return self.previous["actions"][len(self.inputs) - 1]
        start = perf_counter_ns()
        raw = self.actor.act(deepcopy(obs))
        elapsed = (perf_counter_ns() - start) // 1_000_000
        action = engine.clean(raw, obs)
        usage = getattr(self.actor, "usage", None)
        step = _costs(usage[-1] if type(usage) is list and len(usage) == len(self.inputs) else {})
        # A failed final measurement must leave this month incomplete for resume.
        self.actions.append(action)
        self.rows.append({"day": obs["day"], "wall_ms": elapsed, **step})
        return action

    def close(self):
        if self.actor is not None and hasattr(self.actor, "close"):
            self.actor.close()
        if len(self.inputs) != len(DAYS):
            return
        if self.previous is not None:
            ensure(self.previous["observations"] == self.inputs, "cached observations differ")
            self.rows = self.previous["usage"]
        elif len(self.actions) != len(DAYS):
            return
        _measurement(self.rows)
        if self.previous is None:
            _publish(
                self.path,
                _signed(
                    {
                        "identity": self.identity,
                        "actions": self.actions,
                        "usage": self.rows,
                        "observations": self.inputs,
                    }
                ),
            )
        self.measurements.append(self.rows)


def _plan(label, revision, design, repeats, sampled):
    ensure(
        type(repeats) is int and 1 <= repeats <= 100 and type(sampled) is bool,
        "choose 1 to 100 runs",
    )
    ensure(
        all(type(v) is str and 0 < len(v) <= 120 and v.isprintable() for v in (label, revision)),
        "use a short public label and revision",
    )
    return _signed(
        {
            "protocol": BATCH,
            "task": VERSION,
            "agent": label,
            "revision": revision,
            "design": runner._design(**design),
            "repeats": repeats,
            "sampled": sampled,
        }
    )


def _finish(path, obj):
    if path.exists():
        ensure(digest(read_json(path)) == digest(obj), "existing result differs")
    else:
        _publish(path, obj)


def _index(plan, items):
    return _signed({"plan": plan["sha256"], "runs": items})


def _usage(report, measurements):
    ensure(len(measurements) == len(report["tapes"]), "incomplete usage")
    return _signed(
        {"run": report["sha256"], "totals": totals(measurements), "months": measurements}
    )


def collect(
    path,
    agent,
    *,
    revision,
    design,
    repeats=1,
    sampled=False,
    label=None,
    create=None,
    resume=False,
    progress=None,
):
    """A caller-supplied revision identifies the complete agent and provider configuration."""
    path = Path(path)
    plan = _plan(label if label is not None else agent, revision, design, repeats, sampled)
    if resume:
        ensure(
            digest(read_json(path / "plan.json")) == digest(plan),
            "settings changed since checkpoint",
        )
    else:
        path.mkdir(parents=True, exist_ok=False)
        _publish(path / "plan.json", plan)
    make = create or runner.factory(agent)
    items = []
    for i in range(repeats):
        key = f"{i + 1:03}"
        measurements = []

        def session(key=key, i=i, measurements=measurements):
            n = len(measurements)
            checkpoint = path / "sessions" / key / f"{n:06}.json"
            if progress:
                progress(i + 1, n, checkpoint.exists())
            return _Month(make, checkpoint, digest([plan["sha256"], key, n, agent]), measurements)

        report = runner.run(
            agent, label=plan["agent"], sampled=sampled, create=session, **plan["design"]
        )
        usage = _usage(report, measurements)
        _finish(path / f"run-{key}.json", report)
        _finish(path / f"usage-{key}.json", usage)
        items.append({"run": report["sha256"], "usage": usage["sha256"]})
    _finish(path / "index.json", _index(plan, items))
    return verify(path)


def verify(path):
    """Only portable files are needed. Cached sessions and the agent are never opened."""
    path = Path(path)
    raw = read_json(path / "plan.json")
    plan = _plan(raw["agent"], raw["revision"], raw["design"], raw["repeats"], raw["sampled"])
    ensure(digest(raw) == digest(plan), "invalid plan")
    items = []
    results = []
    for i in range(plan["repeats"]):
        key = f"{i + 1:03}"
        report = read_json(path / f"run-{key}.json")
        runner.verify(report)
        ensure(
            all(report[k] == plan[k] for k in ("design", "agent", "sampled")),
            "run differs from plan",
        )
        data = read_json(path / f"usage-{key}.json")
        usage = _usage(report, data["months"])
        ensure(digest(usage) == digest(data), "usage differs from recorded rows")
        items.append({"run": report["sha256"], "usage": usage["sha256"]})
        results.append(
            {
                "run": i + 1,
                "summary": report["summary"],
                "totals": data["totals"],
                "disagreements": report["prefix_disagreements"],
            }
        )
    ensure(
        digest(read_json(path / "index.json")) == digest(_index(plan, items)),
        "batch differs from index",
    )
    return {"plan": plan, "results": results}


def main(argv=None):
    cli = argparse.ArgumentParser(prog="daymark batch", description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--agent", required=True)
    run.add_argument("--revision", required=True, help="public code and model configuration ID")
    run.add_argument("--label")
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--resume", action="store_true")
    run.add_argument("--sampled", action="store_true")
    run.add_argument("--repeats", type=int, default=1)
    run.add_argument("--world", action="append", choices=WORLDS)
    run.add_argument("--seed", action="append", type=int)
    run.add_argument("--cap", action="append", type=int)
    run.add_argument("--view", action="append", choices=engine.VIEWS)
    run.add_argument("--no-feedback", action="store_true")
    sub.add_parser("verify").add_argument("path", type=Path)
    a = cli.parse_args(argv)
    try:
        if a.command == "verify":
            result = verify(a.path)
        else:
            result = collect(
                a.out,
                a.agent,
                revision=a.revision,
                label=a.label,
                repeats=a.repeats,
                sampled=a.sampled,
                resume=a.resume,
                design={
                    "worlds": a.world or ["studio"],
                    "seeds": a.seed or [0],
                    "caps": a.cap or [1],
                    "views": a.view or ["own"],
                    "feedback": not a.no_feedback,
                },
            )
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, KeyError, TypeError, ImportError, IndexError, RuntimeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
