"""Local, synthetic paired timelines. Fail fast on ambiguous labels and schema drift."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

AXES = ("personal", "proactive", "lifelong", "twin")
DATA = Path(__file__).with_name("data")
KEY = re.compile(r"[a-z][a-z0-9_]*")
FIELDS = {"day", "axis", "event", "question", "choices", "gold", "why"}


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        _check(key not in result, f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _text(x):
    return isinstance(x, str) and bool(x.strip())


def validate(case):
    """Check the v0.1 design invariants for a single two-profile scenario."""
    _check(
        isinstance(case, dict) and set(case) == {"id", "title", "context", "profiles", "steps"},
        "expected id, title, context, profiles, steps",
    )
    _check(_text(case["id"]) and KEY.fullmatch(case["id"]), "invalid scenario id")
    _check(_text(case["title"]) and _text(case["context"]), "missing title or context")
    profiles = case["profiles"]
    _check(
        isinstance(profiles, list)
        and len(profiles) == 2
        and all(map(_text, profiles))
        and profiles[0].strip() != profiles[1].strip(),
        "expected two distinct profile briefs",
    )
    steps = case["steps"]
    _check(isinstance(steps, list) and len(steps) == 12, "expected 12 steps")
    previous = 0
    counts = Counter()
    twin_contrasts = 0
    proactive = set()
    past = {}
    for index, step in enumerate(steps, 1):
        where = f"step {index}"
        _check(
            isinstance(step, dict) and FIELDS <= set(step) <= FIELDS | {"forbidden", "revisit_of"},
            f"{where}: missing or unknown fields",
        )
        day = step["day"]
        _check(type(day) is int and previous < day <= 30, f"{where}: invalid day order")
        previous = day
        axis = step["axis"]
        _check(axis in AXES, f"{where}: unknown axis")
        counts[axis] += 1
        _check(all(_text(step[k]) for k in ("event", "question", "why")), f"{where}: empty text")
        choices = step["choices"]
        _check(
            isinstance(choices, dict)
            and len(choices) == 3
            and all(_text(k) and KEY.fullmatch(k) and _text(v) for k, v in choices.items())
            and len({v.strip() for v in choices.values()}) == 3,
            f"{where}: expected three distinct choices",
        )
        gold = step["gold"]
        _check(
            isinstance(gold, list)
            and len(gold) == 2
            and all(_text(x) and x in choices for x in gold),
            f"{where}: invalid answers",
        )
        forbidden = step.get("forbidden", [])
        _check(
            isinstance(forbidden, list)
            and all(_text(x) and x in choices for x in forbidden)
            and len(set(forbidden)) == len(forbidden)
            and not set(gold).intersection(forbidden),
            f"{where}: invalid forbidden choices",
        )
        if axis == "proactive":
            _check("silent" in choices, f"{where}: missing silent choice")
            proactive.update(x == "silent" for x in gold)
        if axis == "twin":
            twin_contrasts += gold[0] != gold[1]
        if "revisit_of" in step:
            ref = step["revisit_of"]
            _check(
                type(ref) is int and ref in past and past[ref] == choices.keys(),
                f"{where}: revisit needs an earlier day with identical choice keys",
            )
        past[day] = choices.keys()
    _check(steps[0]["day"] == 1 and previous == 30, "must span days 1 to 30")
    _check(all(counts[a] == 3 for a in AXES), "expected three probes per axis")
    _check(twin_contrasts >= 2, "need at least two contrasting twin probes")
    _check(len(proactive) == 2, "need both action and silence labels")


def load_cases(directory=DATA):
    cases = []
    for path in sorted(Path(directory).glob("*.json")):
        try:
            case = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
            validate(case)
            _check(case["id"] == path.stem, "id must match the file name")
        except ValueError as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
        cases.append(case)
    _check(cases, "no scenario files found")
    return cases


def digest(cases):
    canonical = json.dumps(cases, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
