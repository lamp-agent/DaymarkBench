"""Record paired decision panels and reconstruct every simulated charge offline."""

from contextlib import ExitStack
from copy import deepcopy
from importlib import import_module
from itertools import product

from daymark.live.catalog import digest, ensure, text
from daymark.live.runner import _create

from . import catalog, metrics
from .policies import AGENTS, DEFAULT_AGENT, Control


def _factory(agent):
    if agent in AGENTS:
        return lambda: Control(agent)
    module, sep, name = agent.partition(":")
    ensure(
        sep and name.isidentifier() and all(piece.isidentifier() for piece in module.split(".")),
        "choose a Twin control or package.module:create",
    )
    return getattr(import_module(module), name, None)


def _settings(seeds, views, cap):
    ensure(
        type(seeds) is list
        and seeds
        and all(type(s) is int and s >= 0 for s in seeds)
        and len(set(seeds)) == len(seeds),
        "expected distinct nonnegative integer seeds",
    )
    ensure(
        type(views) is list
        and views
        and all(v in catalog.VIEWS for v in views)
        and len(set(views)) == len(views),
        "expected distinct history views",
    )
    ensure(type(cap) is int and 0 <= cap <= catalog.SIZE, "review cap must be an integer in [0, 8]")
    return {"seeds": sorted(seeds), "views": [v for v in catalog.VIEWS if v in views], "cap": cap}


def _record(agent, design, sampled, *, create=None, tapes=None, explain=None):
    seeds, views, cap = design["seeds"], design["views"], design["cap"]
    ensure(text(agent, 160) and type(sampled) is bool, "invalid agent name or sampling flag")
    if create is None:
        n = len(seeds) * len(views) * len(catalog.CASES) * len(catalog.GRANTS)
        ensure(type(tapes) is list and len(tapes) == n, "incomplete Twin decisions")
    stimuli = []
    records = []
    panels = []
    conflicts = 0
    detail = None
    for seed in seeds:
        story = catalog.build(seed)
        seen = {}
        for person, grant, view in product(catalog.CASES, catalog.GRANTS, views):
            pace, focus, tighter = person
            key = {
                "seed": seed,
                "pace": pace,
                "focus": focus,
                "tighter": tighter,
                "grant": grant,
                "view": view,
            }
            obs = catalog.observe(story, person, view, grant, cap)
            truth = catalog.answers(story, person)
            public = digest(obs)
            stimuli.append(digest([key, public, truth]))
            if create is None:
                action = metrics.clean(tapes[len(records)]["action"], cap)
            else:
                with ExitStack() as stack:
                    actor = _create(stack, create)
                    action = metrics.clean(actor.act(deepcopy(obs)), cap)
            conflicts += seen.setdefault(public, action) != action
            ensure(
                sampled or conflicts == 0, "different actions for identical inputs, use --sampled"
            )
            rows = metrics.settle(obs, truth, action)
            episode = {**key, "observation": obs, "action": action, "rows": rows}
            if len(records) == explain:
                detail = episode
            panels.append({**key, "rows": rows})
            records.append({**key, "action": action, "trace_sha256": digest(episode)})
    report = {
        "protocol": catalog.VERSION,
        "agent": agent,
        "sampled": sampled,
        "prefix_disagreements": conflicts,
        "design": design,
        "digest": digest([catalog.VERSION, design, stimuli]),
        **metrics.summarize(panels, views),
        "tapes": records,
    }
    return {**report, "sha256": digest(report)}, detail


def run(agent=DEFAULT_AGENT, *, seeds, create=None, views=None, cap=2, sampled=False):
    """One independent, eight-choice panel per person, grant and history treatment."""
    design = _settings(seeds, list(catalog.VIEWS) if views is None else views, cap)
    ensure(text(agent, 160), "invalid public agent name")
    make = _factory(agent) if create is None else create
    ensure(callable(make), "a session factory is required")
    return _record(agent, design, sampled, create=make)[0]


def _replay(report, index=None):
    ensure(
        type(report) is dict and report.get("protocol") == catalog.VERSION, "wrong Twin protocol"
    )
    try:
        rebuilt, detail = _record(
            report["agent"],
            _settings(**report["design"]),
            report["sampled"],
            tapes=report["tapes"],
            explain=index,
        )
        ensure(digest(report) == digest(rebuilt), "Twin decisions, consequences or scores differ")
    except (TypeError, KeyError, IndexError) as exc:
        raise ValueError("malformed Twin recording") from exc
    return rebuilt, detail


def verify(report):
    """Never import or contact an agent named by a saved recording."""
    return _replay(report)[0]


def trace(report, index):
    ensure(type(index) is int and index >= 0, "expected a zero-based tape index")
    _, detail = _replay(report, index)
    ensure(detail is not None, "tape index outside recording")
    return detail


def summary(report):
    """Flat counts on the selected treatments of a freshly run or verified report."""
    return report["summary"].copy()
