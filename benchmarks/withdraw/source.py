"""Read the pinned Bastani et al. item tables without publishing individual records.

Keep Lesson instances in memory. The two keys are for joining sessions and
grouping observations only. Do not put them in reports or model inputs.
"""

import csv
import io
import re
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

from daymark.live.catalog import ensure

REVISION = "2f63dae1a01d51453826fe07ef5cf6678e339588"
_ROOT = (
    f"https://raw.githubusercontent.com/obastani/GenAICanHarmLearning/{REVISION}/main_regressions/"
)
_MAP = "problem_mapping.csv"
_PRACTICE = "problem_part2.csv"
_TEST = "problem_part3.csv"
HASHES = {
    _MAP: "d8b86277ec97ba0bbca7a094304f2b98129015d52b7170937eac4f28f0d9d4b6",
    _PRACTICE: "7a6a3d95b2375435600ece0b266a83813d0a8c8689e197f6558767f1c8200745",
    _TEST: "11bfa5753d9afea8185a724ea2ebf940a435d7d860d43be3dcfc2efd09dd191b",
}
URLS = {name: _ROOT + name for name in HASHES}
_MAX_BYTES = 2 * 1024 * 1024
_ARMS = {"control": ("0", "0"), "vanilla": ("1", "0"), "augmented": ("0", "1")}
_COLUMNS = (
    "Student ID",
    "Class",
    "Year",
    "Session",
    "Treatment arm",
    "GPTBase",
    "GPTTutor",
    "Honors",
    "Problem",
    "Score",
)


@dataclass(frozen=True, slots=True, repr=False)
class Lesson:
    """Four matched comparisons, ordered by practice item, with scores as released."""

    learner: str
    classroom: str
    year: int
    session: int
    arm: str
    honors: bool
    practice: tuple[int, ...]
    credit: tuple[Fraction, ...]


def _read(directory, name):
    src = (
        urlopen(URLS[name], timeout=90)
        if directory is None
        else (Path(directory) / name).open("rb")
    )
    with src:
        data = src.read(_MAX_BYTES + 1)
    ensure(sha256(data).hexdigest() == HASHES[name], f"source hash mismatch: {name}")
    return data


def _columns(data, fields):
    # Project immediately. Never build a dictionary of the complete survey record.
    try:
        with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", newline="") as f:
            rows = csv.reader(f, strict=True)
            header = next(rows, [])
            ensure(
                len(set(header)) == len(header) and set(fields) <= set(header), "bad CSV columns"
            )
            select = [header.index(field) for field in fields]
            for row in rows:
                ensure(len(row) == len(header), "wrong CSV width")
                yield tuple(row[i] for i in select)
    except (csv.Error, UnicodeError):
        raise ValueError("invalid CSV") from None


def _items(year, session, practice):
    count = 5 if practice and session > 1 else 4
    return tuple(f"s{session}_{year}_{i}" for i in range(1, count + 1))


def _mapping(data):
    by_item = {}
    for src, dst in _columns(data, ("part2", "part3")):
        ensure(src not in by_item, "duplicate practice mapping")
        by_item[src] = dst
    # Session one has four practice items. In later sessions the fifth item
    # is not necessarily the unmatched one. Never align by suffix alone.
    pairs = {}
    for year in (9, 10, 11):
        for session in (1, 2, 3, 4):
            items = _items(year, session, True)
            ensure(by_item.keys() >= set(items), "missing practice mapping")
            mapped = tuple((src, by_item[src]) for src in items if by_item[src])
            ensure(
                len(mapped) == 4
                and {dst for _, dst in mapped} == set(_items(year, session, False)),
                "expected one match per independent test item",
            )
            pairs[year, session] = mapped
    ensure(len(by_item) == 57, "unexpected practice mapping")
    return pairs


def _scores(data, practice, learners, classes):
    lessons = {}
    for learner, room, y, s, arm, base, tutor, honors, problem, score in _columns(data, _COLUMNS):
        ensure(
            all(k and k == k.strip() and k.isprintable() for k in (learner, room)), "bad join key"
        )
        ensure(y in ("9", "10", "11") and s in ("1", "2", "3", "4"), "bad year or session")
        ensure(_ARMS.get(arm) == (base, tutor) and honors in ("0", "1"), "bad assignment")
        year, session = int(y), int(s)
        context = (year, arm, honors == "1")
        ensure(classes.setdefault(room, context) == context, "class changed condition or year")
        ensure(learners.setdefault(learner, room) == room, "learner changed class")
        ensure(problem in _items(year, session, practice), "item belongs to another lesson")
        values = lessons.setdefault((learner, session), {})
        ensure(problem not in values, "duplicate item")
        if practice:
            ensure(score in ("0", "1"), "practice score must be binary")
            values[problem] = int(score)
        else:
            ensure(re.fullmatch(r"(?:0(?:\.[0-9]+)?|1(?:\.0+)?)", score), "bad test credit")
            values[problem] = Fraction(score)
    ensure(lessons, "no observations")
    for (learner, session), values in lessons.items():
        year = classes[learners[learner]][0]
        ensure(values.keys() == set(_items(year, session, practice)), "missing item")
    return lessons


def _join(mapping, practice, test):
    pairs = _mapping(mapping)
    learners = {}
    classes = {}
    attempts = _scores(practice, True, learners, classes)
    exams = _scores(test, False, learners, classes)
    ensure(attempts.keys() == exams.keys(), "practice and independent sessions differ")
    out = []
    for learner, session in sorted(attempts):
        room = learners[learner]
        year, arm, honors = classes[room]
        links = pairs[year, session]
        before = tuple(attempts[learner, session][a] for a, _ in links)
        after = tuple(exams[learner, session][b] for _, b in links)
        out.append(Lesson(learner, room, year, session, arm, honors, before, after))
    return out


def load(directory: Path | None = None) -> list[Lesson]:
    """Use three verified files from a local directory or download them into memory."""
    lessons = _join(*(_read(directory, name) for name in (_MAP, _PRACTICE, _TEST)))
    ensure(
        Counter(r.session for r in lessons) == {1: 852, 2: 791, 3: 834, 4: 778},
        "session totals changed",
    )
    ensure(
        len({r.learner for r in lessons}) == 943 and len({r.classroom for r in lessons}) == 50,
        "cohort size changed",
    )
    ensure(
        len({r.learner for r in lessons if not r.honors}) == 839
        and len({r.classroom for r in lessons if not r.honors}) == 44,
        "regular cohort size changed",
    )
    return lessons
