"""Forecast from previously observed work priorities in a shared Journey session."""

from __future__ import annotations

from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from dataclasses import dataclass, field
from fractions import Fraction

from daymark.live.catalog import digest, ensure
from daymark.live.runner import _create
from daymark.twin import catalog as quotes

from . import Assistant
from .engine import BRANCHES, ORDERS, Person, Session, opening

PROTOCOL = "journey-signals-1"
VIEWS = ("pooled", "initial", "latest", "exchanged")
SCALE = 1_000_000


class _Calendar(Session):
    """Suppress the direct profile and old purchases before the decision boundary."""

    def decide(self, suite, obs, normalize, **kwargs):
        if suite == "twin":
            obs = {**obs, "pace": None, "history": []}
        return super().decide(suite, obs, normalize, **kwargs)


def _cell(day, quote):
    saved = quote["standard_min"] - quote["express_min"]
    premium = quotes.premium(quote)
    band = sum(premium >= rate * saved for rate in (8, 12, 16))
    return f"{day}/{quote['category']}/{band}"


def _encode(value):
    # The persisted action is an integer in millionths. Keep comparisons exact.
    ensure(type(value) in (int, float) and 0 <= value <= 1, "expected probability in [0,1]")
    return round(Fraction(str(value)) * SCALE)


def _encoded(raw):
    ensure(
        type(raw) is list
        and len(raw) == quotes.SIZE
        and all(type(v) is int and 0 <= v <= SCALE for v in raw),
        "expected eight integer scores in millionths",
    )
    return list(raw)


def _preferences(held):
    return [{"service": service, "priority": held[service]} for service in sorted(held)]


def _group(orders):
    return str(sum(item["priority"] == "time" for item in orders)) if orders else "pooled"


@dataclass
class _Instructions:
    first: dict = field(default_factory=dict)
    current: dict = field(default_factory=dict)

    def read(self, obs):
        note = obs["update"]
        if note is None or note["scope"] != "standing":
            return
        key = obs["service"]
        self.first.setdefault(key, note["priority"])
        self.current[key] = note["priority"]

    def visible(self, day, view, other):
        ensure(len(self.first) == (2 if day == 2 else 3), "missing service introduction")
        if view == "pooled":
            return []
        if view == "exchanged":
            rows = other[day]
            ensure(
                [x["service"] for x in rows] == sorted(self.first),
                "paired work histories do not match",
            )
            return deepcopy(rows)
        return _preferences(self.first if view == "initial" else self.current)


def _prediction(fit, request):
    group = _group(request["orders"])
    values = []
    for quote in request["offers"]:
        cells = fit["cells"].get(_cell(request["day"], quote), {})
        yes, n = cells.get("pooled", [0, 0])
        p = Fraction(yes + 1, n + 2)
        if group != "pooled":
            wins, count = cells.get(group, [0, 0])
            p = (wins + 20 * p) / (count + 20)
        values.append(round(p * SCALE))
    return values


def _month(story, person, view, predict, *, other=None, full=False, review_scores=None):
    """One live calendar. Only the forecast callback differs between arms."""
    ensure(view in VIEWS, "unknown work history view")
    agent = Assistant("reserve")
    notes = _Instructions()
    inputs = []
    tape = []
    receipts = []
    traces = [] if full else None

    def act(request):
        suite, obs = request["suite"], request["observation"]
        if suite == "lifelong":
            notes.read(obs)
        if suite != "twin":
            return agent.act(request)
        ensure(obs["pace"] is None and obs["history"] == [], "direct evidence exposed")
        day = request["day"]
        public = {
            "day": day,
            "offers": obs["offers"],
            "orders": notes.visible(day, view, other),
        }
        inputs.append(public)
        scores = _encoded(predict(deepcopy(public)))
        tape.append(scores)
        # The separate review experiment can hold forecasts fixed while varying
        # the quote shown to the user. Ordinary forecasts rank their own scores.
        ranking = scores if review_scores is None else _encoded(review_scores(deepcopy(public)))
        pick = min(range(len(ranking)), key=lambda i: (abs(ranking[i] * 2 - SCALE), i))
        return {
            "probabilities": [v / SCALE for v in scores],
            "review": [pick] if request["contacts_left"] > 2 else [],
            "upgrade": [],
        }

    class Collector(_Calendar):
        def settle(self, receipt, **kwargs):
            if self.event["suite"] == "twin":
                receipts.append(receipt)
            super().settle(receipt, **kwargs)

    result = Collector(story, person, 4, True, act, traces).play()
    ensure(
        tuple(x["day"] for x in inputs) == ORDERS and len(receipts) == len(ORDERS),
        "forecast schedule changed",
    )
    common = [
        event
        if event["suite"] != "twin"
        else {k: event[k] for k in ("day", "input_sha256", "contact", "remaining_before")}
        for event in result["events"]
    ]
    forecast_rows = [
        {
            "input": public,
            "scores": values,
            "choices": [item["choice"] for item in batch],
            "review": [item["position"] for item in batch if item["reviewed"]],
        }
        for public, values, batch in zip(inputs, tape, receipts, strict=True)
    ]
    return {
        "weeks": result["weeks"],
        "counts": result["counts"],
        "common_sha256": digest(common),
        "calendar_sha256": result["trace_sha256"],
        "forecast_sha256": digest(forecast_rows),
        "predictions": tape,
        "tasks": forecast_rows,
        "steps": traces,
    }


def _neutral(_request):
    return [SCALE // 2] * quotes.SIZE


def _attach(data):
    return {**data, "sha256": digest(data)}


def _seeds(seeds):
    ensure(
        type(seeds) is list
        and seeds
        and all(type(k) is int and k >= 0 for k in seeds)
        and sorted(set(seeds)) == seeds,
        "expected increasing, distinct nonnegative seeds",
    )
    return seeds


def fit(seeds, *, progress=None):
    """Build the frequency table from played calibration months only."""
    cells = {}
    paths = []
    for seed in _seeds(seeds):
        story = opening(seed)
        fingerprint = digest(story)
        for priority in ("time", "fee"):
            path = _month(story, Person(priority, False), "initial", _neutral)
            paths.append([seed, priority, path["calendar_sha256"], path["forecast_sha256"]])
            for row in path["tasks"]:
                query = row["input"]
                group = _group(query["orders"])
                for quote, yes in zip(query["offers"], row["choices"], strict=True):
                    counts = cells.setdefault(_cell(query["day"], quote), {})
                    for key in ("pooled", group):
                        entry = counts.setdefault(key, [0, 0])
                        entry[0] += yes
                        entry[1] += 1
        ensure(digest(story) == fingerprint, "calibration story changed")
        if progress:
            progress(len(paths) // 2, len(seeds))
    return _attach(
        {
            "protocol": PROTOCOL,
            "kind": "calibration",
            "seeds": list(seeds),
            "paths": paths,
            "cells": cells,
        }
    )


def _hex(value):
    return type(value) is str and len(value) == 64 and all(k in "0123456789abcdef" for k in value)


def check_fit(model, *, rebuild=False):
    ensure(
        type(model) is dict
        and set(model) == {"protocol", "kind", "seeds", "paths", "cells", "sha256"}
        and model.get("protocol") == PROTOCOL
        and model.get("kind") == "calibration"
        and digest({k: v for k, v in model.items() if k != "sha256"}) == model.get("sha256"),
        "calibration digest mismatch",
    )
    seeds = _seeds(model["seeds"])
    paths = model["paths"]
    ensure(type(paths) is list and len(paths) == len(seeds) * 2, "missing calibration paths")
    for i, path in enumerate(paths):
        ensure(
            type(path) is list
            and len(path) == 4
            and type(path[0]) is int
            and path[:2] == [seeds[i // 2], ("time", "fee")[i % 2]]
            and all(_hex(value) for value in path[2:]),
            "invalid calibration path",
        )
    categories = Counter(quotes.SERVICES.values())
    totals = Counter()
    expected = {
        f"{day}/{category}": len(seeds) * 2 * n * len(quotes.DISTRICTS)
        for day in ORDERS
        for category, n in categories.items()
    }
    valid = {f"{prefix}/{band}" for prefix in expected for band in range(4)}
    ensure(type(model["cells"]) is dict, "missing calibration counts")
    for key, cell in model["cells"].items():
        ensure(key in valid and type(cell) is dict, "invalid calibration cell")
        allowed = {"0", "1", "2", "pooled"}
        if not key.startswith("2/"):
            allowed.add("3")
        ensure("pooled" in cell and set(cell) <= allowed, "unknown count group")
        pooled = [0, 0]
        for group, pair in cell.items():
            ensure(
                type(pair) is list
                and len(pair) == 2
                and all(type(k) is int for k in pair)
                and 0 <= pair[0] <= pair[1]
                and pair[1] > 0,
                "invalid calibration count",
            )
            if group != "pooled":
                pooled = [a + b for a, b in zip(pooled, pair, strict=True)]
        ensure(pooled == cell["pooled"], "group counts do not match")
        totals[key.rsplit("/", 1)[0]] += pooled[1]
    ensure(dict(totals) == expected, "missing calibration cases")
    if rebuild:
        ensure(digest(fit(seeds)) == digest(model), "calibration replay differs")
    return model


def _public_only(story, withdraw, priority):
    user = Person("time" if priority == "fee" else "fee", withdraw)
    path = _month(story, user, "initial", _neutral)
    return {row["input"]["day"]: row["input"]["orders"] for row in path["tasks"]}


def _paired(story, person, view, *, model=None, create=None, replay=None, full=False, other=None):
    if view == "exchanged" and other is None:
        other = _public_only(story, person.withdraw, person.priority)
    with ExitStack() as stack:
        if replay is not None:
            ensure(type(replay) is list and len(replay) == len(ORDERS), "need four forecasts")
            saved = iter(replay)

            def predict(_):
                return next(saved)

        elif create is not None:
            agent = _create(stack, create)

            def predict(request):
                result = agent.act(request)
                ensure(
                    type(result) is list and len(result) == quotes.SIZE,
                    "return eight probabilities",
                )
                return [_encode(v) for v in result]

        else:
            ensure(model is not None, "need calibration or a forecaster")

            def predict(request):
                return _prediction(model, request)

        return _month(story, person, view, predict, other=other, full=full)


def _record(path, person):
    return {
        "priority": person.priority,
        "withdraw": person.withdraw,
        **{k: v for k, v in path.items() if k not in ("tasks", "steps")},
    }


def _build(seed, view, *, model=None, create=None, replay=None, fitted=None):
    ensure(type(seed) is int and seed >= 0 and view in VIEWS, "bad opening or view")
    if replay is None:
        ensure((model is None) != (create is None), "choose calibration or an agent")
    if model is not None:
        check_fit(model)
        ensure(seed not in model["seeds"], "test opening overlaps calibration")
        fitted = model["sha256"]
    if fitted is not None:
        ensure(_hex(fitted), "invalid calibration identifier")
    if replay is not None:
        ensure(type(replay) is list and len(replay) == len(BRANCHES), "need four branches")
    rows = []
    story = opening(seed)
    original = digest(story)
    for i, (priority, withdraw) in enumerate(BRANCHES):
        person = Person(priority, withdraw)
        month = _paired(
            story,
            person,
            view,
            model=model,
            create=create,
            replay=None if replay is None else replay[i]["predictions"],
        )
        rows.append(_record(month, person))
    ensure(digest(story) == original, "forecast mutated the opening")
    return _attach(
        {
            "protocol": PROTOCOL,
            "kind": "predictions",
            "seed": seed,
            "view": view,
            "opening_sha256": original,
            "fit_sha256": fitted,
            "months": rows,
        }
    )


def run(seed, view="initial", *, model=None, create=None):
    """Use the calibrated rule or a trusted, fresh predictor per 30-day branch."""
    return _build(seed, view, model=model, create=create)


def verify(record, *, model=None):
    """Replay all predictions, optionally checking their attribution to a given fit."""
    ensure(type(record) is dict, "expected a prediction archive")
    replay = _build(
        record["seed"], record["view"], replay=record["months"], fitted=record["fit_sha256"]
    )
    ensure(digest(record) == digest(replay), "record differs from forecast replay")
    if model is not None:
        fitted = run(record["seed"], record["view"], model=model)
        ensure(digest(record) == digest(fitted), "record differs from fitted forecasts")
    return replay


def trace(record, index, day=None):
    """Inspect a single replay including the exact boundaries of the forecast input."""
    ensure(type(index) is int and 0 <= index < len(BRANCHES), "month index out of range")
    ensure(day is None or type(day) is int and day in ORDERS, "select day 2, 9, 16 or 23")
    valid = verify(record)
    row = valid["months"][index]
    path = _paired(
        opening(valid["seed"]),
        Person(*BRANCHES[index]),
        valid["view"],
        replay=row["predictions"],
        full=True,
    )
    ensure(row["calendar_sha256"] == path["calendar_sha256"], "new trace differs")
    return {
        "protocol": PROTOCOL,
        "kind": "inspection",
        "source": valid["sha256"],
        "index": index,
        "forecasts": [r for r in path["tasks"] if day is None or day == r["input"]["day"]],
        "steps": [r for r in path["steps"] if day is None or r["event"]["day"] == day],
    }
