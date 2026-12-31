"""Generate and reconstruct matched public panels. Playback never loads an actor."""

from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
from importlib import import_module
from random import Random
from statistics import quantiles

from daymark.live.catalog import digest, ensure, text

from . import audit, engine
from .policies import NAMES, Policy, revise
from .tasks import FAMILIES, build

DEFAULT_AGENT = "constraints"


def factory(name):
    if name in NAMES:
        return lambda: Policy(name)
    module, sep, entry = name.partition(":")
    ensure(
        sep and entry.isidentifier() and all(p.isidentifier() for p in module.split(".")),
        "use a built-in control or module:factory",
    )
    create = getattr(import_module(module), entry, None)
    ensure(callable(create), "missing actor factory")
    return create


def _execute(create, case, branch, view):
    with ExitStack() as stack:
        actor = create()
        if getattr(actor, "close", None) is not None:
            stack.callback(actor.close)
        ensure(callable(getattr(actor, "act", None)), "expected act(observation)")
        return engine.play(case, branch, view, actor.act)


def _seeds(split, seeds):
    ensure(split in FAMILIES, "bad split")
    ensure(
        type(seeds) is list
        and seeds
        and all(type(s) is int and s >= 0 for s in seeds)
        and len(set(seeds)) == len(seeds),
        "use distinct nonnegative seeds",
    )
    return sorted(seeds)


def _fingerprint(split, seeds, cases):
    return digest([engine.VERSION, split, seeds, cases, engine.REVIEWS])


def manifest(*, seeds, split="public"):
    """Fingerprint the entire stimulus panel before any actor is instantiated."""
    seeds = _seeds(split, seeds)
    cases = [build(split, seed) for seed in seeds]
    return {
        "protocol": engine.VERSION,
        "split": split,
        "family": FAMILIES[split],
        "seeds": seeds,
        "design_sha256": _fingerprint(split, seeds, cases),
        "instructions_sha256": sha256(engine.INSTRUCTIONS.encode("utf-8")).hexdigest(),
        "sessions_per_view": len(seeds) * len(engine.BRANCHES),
        "decisions_per_view": len(seeds) * len(engine.BRANCHES) * 3,
        "reviews_per_session": engine.REVIEWS,
        "primary": "checkpoint_and_release",
        "views": list(engine.VIEWS),
    }


def _panel(agent, split, seeds, view, create=None, tapes=None, repair=None):
    ensure(text(agent, 160), "expected a short public agent name")
    ensure(view in engine.VIEWS, "bad rendering")
    seeds = _seeds(split, seeds)
    if create is None:
        ensure(
            type(tapes) is list and len(tapes) == len(seeds) * len(engine.BRANCHES),
            "incomplete panel",
        )
    cases = [build(split, seed) for seed in seeds]
    records = []
    disagreements = 0
    for seed, case in zip(seeds, cases, strict=True):
        seen = {}
        for branch in engine.BRANCHES:
            if create is None:
                steps = engine.replay(case, branch, view, tapes[len(records)])
            else:
                steps = _execute(create, case, branch, view)
            previous = ""
            for step in steps:
                prefix = digest([previous, step["observation"]])
                action = step["action"]
                disagreements += seen.setdefault(prefix, action) != action
                previous = digest([prefix, action])
            outcome = engine.outcome(steps)
            ensure(
                digest(outcome) == digest(audit.recount(case, branch, view, steps)),
                "separate scorer disagrees",
            )
            records.append(
                {
                    "seed": seed,
                    "profile": branch[0],
                    "withdraw": branch[1],
                    "shock": branch[2],
                    "actions": [s["action"] for s in steps],
                    "trace_sha256": digest(steps),
                    "outcome": outcome,
                }
            )
    result = {
        "protocol": engine.VERSION,
        "split": split,
        "family": FAMILIES[split],
        "seeds": seeds,
        "agent": agent,
        "view": view,
        "design_sha256": _fingerprint(split, seeds, cases),
        "last_action_repair": repair,
        "prefix_disagreements": disagreements,
        "metrics": engine.summarize([r["outcome"] for r in records]),
        "records": records,
    }
    return {**result, "sha256": digest(result)}


def run(agent=DEFAULT_AGENT, *, seeds, create=None, view="raw", split="public"):
    """Run eight fresh sessions per seed, with three decisions per session."""
    make = factory(agent) if create is None else create
    ensure(callable(make), "missing actor factory")
    return _panel(agent, split, seeds, view, create=make)


def _replay(report, row):
    branch = row["profile"], row["withdraw"], row["shock"]
    return engine.replay(
        build(report["split"], row["seed"]), branch, report["view"], row["actions"]
    )


def _guard(raw):
    ensure(
        raw["view"] == "raw" and raw["last_action_repair"] is None,
        "repair needs the original raw run",
    )
    tapes, originals = [], []
    for row in raw["records"]:
        steps = _replay(raw, row)
        tapes.append([*row["actions"][:2], revise(steps)])
        originals.append(row["actions"][-1])
    repair = {"source_sha256": raw["sha256"], "original_last": originals}
    return _panel(raw["agent"], raw["split"], raw["seeds"], "raw", tapes=tapes, repair=repair)


def verify(report):
    """Validate every action, intermediate observation, outcome and optional intervention."""
    ensure(
        type(report) is dict and report.get("protocol") == engine.VERSION, "wrong holdout protocol"
    )
    try:
        ensure(type(report["records"]) is list, "missing action records")
        tapes = [row["actions"] for row in report["records"]]
        args = report["agent"], report["split"], report["seeds"], report["view"]
        intervention = report["last_action_repair"]
        if intervention is None:
            rebuilt = _panel(*args, tapes=tapes)
        else:
            prior = intervention["original_last"]
            ensure(type(prior) is list and len(prior) == len(tapes), "bad repair provenance")
            original = [[*t[:2], p] for t, p in zip(tapes, prior, strict=True)]
            rebuilt = _guard(_panel(*args, tapes=original))
        ensure(digest(report) == digest(rebuilt), "holdout replay or aggregate differs")
    except (TypeError, IndexError, KeyError, AttributeError) as exc:
        raise ValueError("malformed holdout report") from exc
    return rebuilt


def summary(report):
    return verify(report)["metrics"]


def trace(report, index):
    panel = verify(report)
    ensure(type(index) is int and 0 <= index < len(panel["records"]), "index outside panel")
    row = panel["records"][index]
    return {**row, "steps": _replay(panel, row)}


def guard(report):
    """Replay the original observations and intervene only at the final decision."""
    return _guard(verify(report))


def _interval(blocks):
    # The eight cells of an opening move together. A singleton has no estimate
    # of between-opening uncertainty. Report percentage points to three decimals.
    n = len(blocks)
    if n < 2:
        return None
    rng = Random(0)
    changes = [sum(rng.choices(blocks, k=n)) for _ in range(4000)]
    q = quantiles(changes, n=40, method="inclusive")
    return [round(100 * x / (len(engine.BRANCHES) * n), 3) for x in (q[0], q[-1])]


def _contrast(before, after):
    deltas = {k: after["metrics"][k] - v for k, v in before["metrics"].items() if k != "paths"}
    blocks = dict.fromkeys(before["seeds"], 0)
    fixed, lost = [], []
    changed = [0, 0, 0]
    for i, (a, b) in enumerate(zip(before["records"], after["records"], strict=True)):
        for j, (x, y) in enumerate(zip(a["actions"], b["actions"], strict=True)):
            if x != y:
                changed[j] += 1
                break
        primary = "checkpoint_and_release"
        change = int(b["outcome"][primary]) - int(a["outcome"][primary])
        if change:
            blocks[a["seed"]] += change
            (fixed if change > 0 else lost).append(i)
    return {
        "deltas": deltas,
        "first_action_change": changed,
        "fixed": fixed,
        "regressed": lost,
        "paired_delta_pp": round(100 * sum(blocks.values()) / len(before["records"]), 3),
        "paired_interval_pp": _interval(list(blocks.values())),
    }


def contrast(raw, flags):
    """Compare matched fresh trajectories and the last-action-only replay."""
    raw, flags = verify(raw), verify(flags)
    ensure(
        flags["view"] == "flags" and raw["design_sha256"] == flags["design_sha256"],
        "expected a matched raw/flags pair",
    )
    ensure(raw["agent"] == flags["agent"], "agent labels differ")
    guarded = _guard(raw)
    arms = {"raw": raw, "guard": guarded, "flags": flags}
    return {
        "protocol": engine.VERSION,
        "family": raw["family"],
        "agent": raw["agent"],
        "seeds": raw["seeds"],
        "primary": "checkpoint_and_release",
        "runs": {
            key: {
                "sha256": report["sha256"],
                "prefix_disagreements": report["prefix_disagreements"],
                **deepcopy(report["metrics"]),
            }
            for key, report in arms.items()
        },
        "comparisons": {
            f"{b}_minus_{a}": _contrast(arms[a], arms[b])
            for a, b in (("raw", "flags"), ("raw", "guard"), ("guard", "flags"))
        },
    }
