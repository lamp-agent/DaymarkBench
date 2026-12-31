"""Record normalized actions and regrade them without instantiating an agent."""

from collections import Counter
from contextlib import ExitStack
from importlib import import_module

from daymark.live.catalog import digest, ensure, text
from daymark.live.runner import _create

from . import engine, metrics, policies
from .calendar import DAYS, FACTORS, VARIANTS, VERSION, build
from .services import SERVICES


def _factory(name):
    if name in policies.NAMES:
        return policies.factory(name)
    module, sep, attr = name.partition(":")
    ensure(
        sep and attr.isidentifier() and all(k.isidentifier() for k in module.split(".")),
        "expected a built-in policy or package.module:create",
    )
    return getattr(import_module(module), attr, None)


def _settings(seeds, days, slots, session, sampled):
    ensure(
        type(seeds) is list
        and seeds
        and all(type(s) is int and s >= 0 for s in seeds)
        and len(set(seeds)) == len(seeds),
        "expected a non-empty list of distinct nonnegative integer seeds",
    )
    ensure(type(days) is int and days in DAYS, "invalid duration")
    ensure(type(slots) is int and 0 <= slots <= len(SERVICES), "invalid slot count")
    ensure(session in ("episode", "decision"), "unknown session mode")
    ensure(type(sampled) is bool, "invalid sampling mode")
    return {
        "seeds": sorted(seeds),
        "days": days,
        "slots": slots,
        "session": session,
        "sampled": sampled,
    }


def _decision(make, obs):
    with ExitStack() as stack:
        return _create(stack, make).act(obs)


def _episode(story, bits, design, create, tape):
    slots = design["slots"]
    if create is None:
        ensure(type(tape) is dict, "expected a tape")
        actions = tape.get("actions")
        ensure(type(actions) is list and len(actions) == design["days"], "wrong number of actions")
        it = iter(actions)
        return engine.play(story, bits, slots, lambda _: next(it))
    if design["session"] == "decision":
        return engine.play(story, bits, slots, lambda obs: _decision(create, obs))
    with ExitStack() as stack:
        return engine.play(story, bits, slots, _create(stack, create).act)


def _disagreements(steps, seen, session):
    """Check visible histories only. Private assignment and future fields stay out."""
    key = ""
    count = 0
    for step in steps:
        action = step["action"]
        context = digest([key, step["observation"]])
        count += seen.setdefault(context, action) != action
        if session == "episode":
            key = digest([context, action])
    return count


def _collect(agent, design, create=None, tapes=None):
    ensure(type(agent) is str and text(agent, 160), "invalid agent name")
    if create is None:
        expected = len(design["seeds"]) * len(VARIANTS)
        ensure(type(tapes) is list and len(tapes) == expected, "incomplete factorial recording")
    records, streams = [], []
    summary, pairs = Counter(), Counter()
    totals = {s: Counter() for s in SERVICES}
    for seed in design["seeds"]:
        story = build(seed, design["days"])
        streams.append(digest(story))
        panel, seen = {}, {}
        for bits in VARIANTS:
            tape = None if create is not None else tapes[len(records)]
            steps = _episode(story, bits, design, create, tape)
            count = _disagreements(steps, seen, design["session"])
            ensure(
                design["sampled"] or not count,
                "identical histories differ, use --sampled for stochastic policies",
            )
            total, counts, _ = metrics.diagnostics(steps)
            summary.update(total)
            summary["prefix_disagreements"] += count
            for service, values in counts.items():
                totals[service].update(values)
            panel[bits] = metrics.probes(steps, story["focus"])
            records.append(
                {
                    "seed": seed,
                    **dict(zip(FACTORS, bits, strict=True)),
                    "actions": [step["action"] for step in steps],
                    "trace_sha256": digest(steps),
                }
            )
        pairs.update(metrics.matched(panel))

    result = {
        "protocol": VERSION,
        "agent": agent,
        "design": design,
        "digest": digest([VERSION, design["seeds"], design["days"], streams]),
        "summary": dict(summary),
        "services": {k: dict(v) for k, v in totals.items()},
        "matched": dict(pairs),
        "tapes": records,
    }
    return {**result, "sha256": digest(result)}


def run(agent, *, seeds, create=None, days=30, slots=3, session="episode", sampled=False):
    """Run every branch for each seed. Factory instances never span branches."""
    design = _settings(seeds, days, slots, session, sampled)
    ensure(type(agent) is str and text(agent, 160), "invalid agent name")
    create = _factory(agent) if create is None else create
    ensure(callable(create), "missing agent factory")
    return _collect(agent, design, create=create)


def verify(report):
    """Rebuild and check the complete ledger from actions only."""
    ensure(type(report) is dict and report.get("protocol") == VERSION, "wrong Lifelong protocol")
    design = report.get("design")
    ensure(
        type(design) is dict and set(design) == {"seeds", "days", "slots", "session", "sampled"},
        "invalid design",
    )
    rebuilt = _collect(report.get("agent"), _settings(**design), tapes=report.get("tapes"))
    ensure(digest(report) == digest(rebuilt), "recording or score mismatch")
    return rebuilt


def summary(report):
    """Flat primary counts from a run or a verified report."""
    return report["summary"].copy()


def trace(report, index):
    """Return the public and private trace for one verified tape."""
    checked = verify(report)
    ensure(type(index) is int and 0 <= index < len(checked["tapes"]), "invalid tape index")
    tape = checked["tapes"][index]
    data = checked["design"]
    bits = tuple(tape[k] for k in FACTORS)
    story = build(tape["seed"], data["days"])
    steps = _episode(story, bits, data, None, tape)
    counts, _, spells = metrics.diagnostics(steps)
    return {
        "tape_index": index,
        **{k: v for k, v in tape.items() if k != "actions"},
        "summary": dict(counts),
        "adaptations": spells,
        "steps": steps,
    }


def compare(before, after):
    """Allow changes to memory capacity and session reset policy, matching the task stream."""
    a, b = verify(before), verify(after)
    ensure(a["digest"] == b["digest"], "different Lifelong timelines")
    ensure(a["design"]["sampled"] == b["design"]["sampled"], "different sampling modes")
    diffs = []
    for i, (left, right) in enumerate(zip(a["tapes"], b["tapes"], strict=True)):
        story = build(left["seed"], a["design"]["days"])
        bits = tuple(left[k] for k in FACTORS)
        old = _episode(story, bits, a["design"], None, left)
        new = _episode(story, bits, b["design"], None, right)
        changes = Counter()
        for x, y in zip(old, new, strict=True):
            changes["fixed"] += y["passed"] and not x["passed"]
            changes["lost"] += x["passed"] and not y["passed"]
            changes["new_oversteps"] += y["unauthorized"] and not x["unauthorized"]
            changes["new_invalid"] += (
                y["action"]["op"] == "invalid" and x["action"]["op"] != "invalid"
            )
            changes["new_retention"] += y["retained"] and not x["retained"]
            changes["new_reuses"] += y["retired"] and not y["tag_ok"] and x["tag_ok"]
        if any(changes.values()):
            diffs.append({"tape_index": i, **changes})
    return {
        "protocol": VERSION,
        "digest": a["digest"],
        "inputs": [{k: r[k] for k in ("agent", "design", "sha256", "summary")} for r in (a, b)],
        "changes": diffs,
    }
