"""A fixed workflow and opening per archive, with a separate model-facing action order."""

from collections import Counter
from copy import deepcopy
from importlib import import_module
from pathlib import Path

from benchmarks import crosscheck
from benchmarks.panel import identity
from benchmarks.workflows import provider, study
from daymark.delegation import batch, engine, runner
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json

VERSION = "workflow-order-1"
RUNTIMES = study.RUNTIMES
LAYOUTS = ("forward", "reverse", "repeat")
OPENINGS = tuple((world, seed) for seed in range(701, 705) for world in ("studio", "pickup"))
HERE = Path(__file__).resolve().parent


def sources():
    path = HERE / "acquire.py"
    return {path.relative_to(study.ROOT).as_posix(): identity.source_hash(path)}


def _selection(runtime, world, seed, layout):
    ensure(runtime in RUNTIMES and layout in LAYOUTS, "unknown workflow or layout")
    ensure(type(seed) is int and (world, seed) in OPENINGS, "unregistered workflow opening")


def _plan(runtime, world, seed, layout, model, packages):
    _selection(runtime, world, seed, layout)
    base = study._plan(runtime, model, packages)
    code = sources()
    ensure(read_json(HERE / "frozen.json") == code, "workflow order source changed")
    return batch._signed(
        {
            "protocol": VERSION,
            "runtime": runtime,
            "layout": layout,
            "model": model,
            "packages": packages,
            "source": {**base["source"], **code},
            "design": {**base["design"], "worlds": [world], "seeds": [seed]},
        }
    )


def _order(actions, layout):
    # Both mappings are their own inverse. Repeat has a distinct session key.
    ensure(type(actions) is list, "expected workflow candidates")
    return actions[::-1] if layout == "reverse" else actions[:]


def _plain(saved, layout):
    """Check original menu fingerprints, then pass the unchanged replay format to study."""
    if saved is None:
        return None
    batch._checked(saved, ("session", "steps"))
    steps = deepcopy(saved["steps"])
    ensure(type(steps) is list and len(steps) == len(batch.DAYS), "wrong or partial month")
    for step in steps:
        ensure(type(step) is dict, "invalid order step")
        shown = step["call"]["task"]["actions"]
        ensure(
            step.pop("native_menu_sha256", None) == digest(_order(shown, layout)),
            "original menu differs from displayed order",
        )
    return batch._signed({"session": saved["session"], "steps": steps})


class _Month(study._Month):
    def __init__(self, key, out, layout, make, saved, checkpoint, turn):
        super().__init__(None, key, out, saved=_plain(saved, layout), checkpoint=checkpoint)
        self.layout = layout
        if make is not None:
            self.turn = turn()
            self.actor = make(self.choose)

    def choose(self, instructions, context, actions):
        original = digest(actions)
        # Turn decodes the displayed letter to the canonical action before SDK review.
        selected = self.turn(instructions, context, _order(actions, self.layout))
        shown = self.turn.result["task"]["actions"]
        ensure(digest(_order(shown, self.layout)) == original, "SDK menu changed during selection")
        return selected

    def act(self, obs):
        action = super().act(obs)
        row = self.rows[-1]
        shown = row["call"]["task"]["actions"]
        row["native_menu_sha256"] = digest(_order(shown, self.layout))
        return action


def _execute(plan, *, folder=None, saved=None, make=None, progress=None, turn=provider.Turn):
    months = []
    if folder is None:
        ensure(
            type(saved) is list and len(saved) == len(engine.VARIANTS), "missing or extra months"
        )

    def session():
        index = len(months)
        key = digest([plan["sha256"], index])
        checkpoint = None
        if folder is None:
            cached = saved[index]
            ensure(type(cached) is dict, "invalid saved month")
            factory = make
        else:
            checkpoint = folder / "sessions" / f"{index:02d}.json"
            cached = None
            if checkpoint.exists():
                cached = read_json(checkpoint)
                ensure(type(cached) is dict, "invalid cached month")
            factory = make if cached is None else None
        if progress:
            progress(index + 1, cached is not None)
        return _Month(key, months, plan["layout"], factory, cached, checkpoint, turn)

    report = runner.run(plan["runtime"], sampled=True, create=session, **plan["design"])
    crosscheck.verify(report)
    reviews, tools, measures = Counter(), Counter(), []
    for month in months:
        costs = []
        for row in month["steps"]:
            reviews[row["event"]["review"]] += 1
            tools.update(row["event"]["tools"])
            costs.append(
                {"day": row["day"], "wall_ms": row["wall_ms"], **batch._costs(row["call"]["reply"])}
            )
        measures.append(costs)
    usage = batch.totals(measures)
    ensure(
        usage["decisions"] == usage["requests"] == len(engine.VARIANTS) * len(batch.DAYS),
        "incomplete workflow order run",
    )
    return batch._signed(
        {
            "plan": plan,
            "months": months,
            "usage": usage,
            "reviews": dict(reviews),
            "tools": dict(tools),
            "report": report,
        }
    )


def _adapter(runtime):
    ensure(runtime in RUNTIMES, "unknown workflow")
    return import_module("." + runtime, study.__package__).create


def _replay(record, plan, make=None):
    batch._checked(record, ("plan", "months", "usage", "reviews", "tools", "report"))
    ensure(digest(record["plan"]) == digest(plan), "invalid workflow order plan")
    result = _execute(plan, saved=record["months"], make=make)
    ensure(digest(result) == digest(record), "workflow order replay mismatch")
    return result


def verify(record, *, native=False):
    """Rebuild everything from saved replies. Only native replay imports a workflow."""
    try:
        raw = record["plan"]
        (world,) = raw["design"]["worlds"]
        (seed,) = raw["design"]["seeds"]
        plan = _plan(raw["runtime"], world, seed, raw["layout"], raw["model"], raw["packages"])
        if native:
            with study._local_only():
                name = plan["runtime"]
                ensure(
                    study._versions(name) == plan["packages"],
                    "different installed workflow version",
                )
                return _replay(record, plan, _adapter(name))
        return _replay(record, plan)
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError("malformed workflow order record") from exc


def _collect(plan, folder, make, *, resume=False, progress=None, turn=provider.Turn):
    if resume:
        ensure(digest(read_json(folder / "plan.json")) == digest(plan), "different acquisition")
    else:
        folder.mkdir(parents=True, exist_ok=False)
        batch._publish(folder / "plan.json", plan)
    result = _execute(plan, folder=folder, make=make, progress=progress, turn=turn)
    _replay(result, plan)
    batch._finish(folder / "record.json", result)
    return result


def collect(runtime, world, seed, layout, folder, *, resume=False, progress=None):
    """Run one fixed study cell. Resume only complete, verified months from this cell."""
    _selection(runtime, world, seed, layout)
    with study._local_only():
        plan = _plan(runtime, world, seed, layout, provider.metadata(), study._versions(runtime))
        return _collect(plan, Path(folder), _adapter(runtime), resume=resume, progress=progress)
