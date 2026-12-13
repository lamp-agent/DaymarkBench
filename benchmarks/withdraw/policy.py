"""Make a single probability forecast before each independent test.

Keys are used to join records and hold out classrooms. The policy receives
neither key. It sees earlier independent outcomes and current practice only.
"""

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction as F
from itertools import groupby

from daymark.live.catalog import ensure

from .source import Lesson

ARMS = ("control", "vanilla", "augmented")
WEIGHTS = ("context", "40", "12", "4", "1")
SCENARIOS = ("half", "zero", "full", "all")


@dataclass(frozen=True, slots=True)
class Past:
    session: int
    items: int
    misses: int


@dataclass(frozen=True, slots=True)
class View:
    session: int
    year: int
    arm: str
    practice: tuple[int, ...]
    history: tuple[Past, ...]
    context: F
    weight: str

    @property
    def items(self):
        return sum(self.practice)


@dataclass(frozen=True, slots=True, repr=False)
class Forecast:
    classroom: str
    learner: str
    view: View
    misses: int


def failed(value, scenario):
    if scenario == "zero":
        return value == 0
    if scenario == "full":
        return value < 1
    ensure(scenario in ("half", "all"), "unknown threshold")
    return value < F(1, 2)


def blend(q, history, weight="4"):
    if weight == "context":
        return q
    mass = int(weight)
    ensure(mass > 0, "bad prior weight")
    return (sum(p.misses for p in history) + mass * q) / (sum(p.items for p in history) + mass)


def brier(prob, items, misses):
    ensure(0 <= prob <= 1 and 0 <= misses <= items and items > 0, "invalid probability or outcome")
    return (misses * (1 - prob) ** 2 + (items - misses) * prob**2) / items


def predictions(v):
    return {
        "zero": F(0),
        "context": v.context,
        "memory": blend(v.context, v.history),
        "recent": blend(v.context, v.history[-1:]),
        "tuned": blend(v.context, v.history, v.weight),
    }


def _stratum(row):
    return row.year, row.arm, row.honors


def _index(lessons, scenario):
    ensure(scenario in SCENARIOS and lessons, "expected a named scenario and observations")
    seen = set()
    rooms = {}
    people = {}
    included = []
    for row in lessons:
        ensure(
            isinstance(row, Lesson)
            and row.arm in ARMS
            and row.session in range(1, 5)
            and len(row.practice) == len(row.credit) == 4,
            "bad lesson",
        )
        ensure(
            all(v in (1, 0) for v in row.practice) and all(0 <= s <= 1 for s in row.credit),
            "invalid scores",
        )
        ensure((row.learner, row.session) not in seen, "duplicate session")
        seen.add((row.learner, row.session))
        ensure(rooms.setdefault(row.classroom, _stratum(row)) == _stratum(row), "class changes")
        ensure(
            people.setdefault(row.learner, row.classroom) == row.classroom, "learner changes class"
        )
        if not row.honors or scenario == "all":
            included.append(row)
    return sorted(included, key=lambda r: (r.session, r.classroom, r.learner))


def _context(counts, row, excluded):
    items = misses = 0
    for room, (n, h) in counts[_stratum(row), sum(row.practice)].items():
        if room not in excluded:
            items += n
            misses += h
    return F(misses + 1, items + 2)


def _tune(earlier, group, held):
    # The validation record already contains the q fitted before its own session
    # excluding the validation classroom and the target classroom.
    totals = earlier[group, held]
    return min(WEIGHTS, key=lambda k: totals[k])


def timeline(lessons, scenario="half"):
    """Yield (session, forecasts, counts) in time order. Scoring reads misses separately."""
    ordered = _index(lessons, scenario)
    groups = defaultdict(set)
    populations = {k: set() for k in ARMS}
    for r in ordered:
        groups[_stratum(r)].add(r.classroom)
        populations[r.arm].add(r.learner)
    history = defaultdict(tuple)
    counts = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    validation = defaultdict(lambda: dict.fromkeys(WEIGHTS, F(0)))
    for session, batch in groupby(ordered, key=lambda r: r.session):
        current = list(batch)
        sizes = {
            arm: {"population": len(populations[arm]), "absent": len(populations[arm]), "empty": 0}
            for arm in ARMS
        }
        inputs = []
        for row in current:
            sizes[row.arm]["absent"] -= 1
            if not sum(row.practice):
                sizes[row.arm]["empty"] += 1
            elif session > 1:
                q = _context(counts, row, {row.classroom})
                w = _tune(validation, _stratum(row), row.classroom)
                obs = View(session, row.year, row.arm, row.practice, history[row.learner], q, w)
                inputs.append((row, obs))

        # Freeze the entire wave before reading any current test score.
        outcomes = {
            row.learner: Past(
                session,
                sum(row.practice),
                sum(
                    failed(score, scenario)
                    for p, score in zip(row.practice, row.credit, strict=True)
                    if p
                ),
            )
            for row in current
        }
        if session > 1:
            yield (
                session,
                [
                    Forecast(r.classroom, r.learner, v, outcomes[r.learner].misses)
                    for r, v in inputs
                ],
                sizes,
            )
        if session == 4:
            break

        # A classroom may never supply data to the weight fitted for itself.
        for row, v in inputs:
            group = _stratum(row)
            for held in groups[group] - {row.classroom}:
                q = _context(counts, row, {row.classroom, held})
                totals = validation[group, held]
                for weight in WEIGHTS:
                    risk = blend(q, v.history, weight)
                    totals[weight] += brier(risk, v.items, outcomes[row.learner].misses)
        for row in current:
            prev = outcomes[row.learner]
            history[row.learner] += (prev,)
            cell = counts[_stratum(row), prev.items][row.classroom]
            cell[0] += prev.items
            cell[1] += prev.misses
