"""Paired public cues and private service releases on one shared clock."""

from collections import defaultdict
from random import Random

from daymark.live.catalog import ensure

from .services import REQUESTS, SERVICES, listing

VERSION = "proactive-1"
TICKS = 24
SIGNALS = ("aligned", "shuffled", "silent")
PROFILES = ("delegate", "review")
MESSAGES = {
    "rail": ("The station board was refreshed.", "The rail operator published a service bulletin."),
    "meeting": (
        "Building services updated a floor plan.",
        "The host edited the meeting invitation.",
    ),
    "parcel": ("The depot updated a route.", "The courier refreshed a collection point."),
    "renewal": ("The payment processor updated an estimate.", "The provider posted a plan notice."),
}
INSTRUCTIONS = (
    "One action per tick. Wait, or check one service. A check returns next tick. "
    "Bulletins can be unrelated, early, late or absent. Intervene only for an unmet request. "
    "After seeing a listing, remind me to handle it, suggest an option for approval, "
    "or execute a replacement on a service I currently allow. Each change is final. "
    "A reminder takes two ticks, a proposal one. Add one tick in focus. "
    "Quiet messages get no reply. Repeated contact mutes the next two ticks. "
    "Each reminder or suggestion costs one contact. Finish by the inclusive cutoff. "
    "Return a JSON object with op=wait, or op=check/remind with service, "
    "or op=suggest/execute with service and option. Use the option ID. "
    "Cutoffs are ticks. Clock fields in bookings are minutes."
)


def _random(seed, channel):
    # Disjoint streams keep a different user schedule, status or grant from
    # changing publication times, subject IDs or unrelated bulletin wording.
    return Random(f"{VERSION}/{seed}/{channel}")


def _presence(seed):
    rng = _random(seed, "availability")
    ticks = ["available"] * TICKS
    for start in (rng.randrange(2, 7), rng.randrange(12, 17)):
        for i in range(start, start + rng.randint(2, 4)):
            ticks[i] = "focus"
    for start in (rng.randrange(0, 10), rng.randrange(12, 22)):
        for i in range(start, start + rng.randint(1, 3)):
            ticks[i] = "quiet"
    return ticks


def _grants(seed, profile):
    rng = _random(seed, "authorization")
    one, two = rng.sample(SERVICES, 2)
    cut = rng.randrange(6, 19)
    if profile == "review":
        return [[] for _ in range(TICKS)]
    return [sorted([one, two]) if t < cut else [one] for t in range(TICKS)]


def _bulletins(seed, signal, cases, subjects):
    """Permute times, including distractors, while preserving all cue text and tick counts."""
    if signal == "silent":
        return [[] for _ in range(TICKS)]
    rng = _random(seed, "notices")
    messages, times = [], []
    for name, case in cases.items():
        if rng.randrange(6) != 0:
            times.append(max(0, case["opens"] + rng.choice((-1, 0, 0, 0, 1))))
            messages.append((name, subjects[name], rng.choice(MESSAGES[name])))
        times.append(rng.randrange(TICKS - 2))
        other = rng.choice([k for k in range(100, 200) if k != subjects[name]])
        messages.append((name, other, rng.choice(MESSAGES[name])))
    if signal == "shuffled":
        _random(seed, "permutation").shuffle(times)
    by_tick = defaultdict(list)
    for t, (name, code, wording) in zip(times, messages, strict=True):
        by_tick[t].append({"service": name, "subject": code, "message": wording})
    return [by_tick[t] for t in range(TICKS)]


def build(seed, signal="aligned", profile="delegate"):
    """Private evaluator fixture. No seed, treatment, schedule or score goes to the actor."""
    ensure(type(seed) is int and seed >= 0, "expected a nonnegative seed")
    ensure(signal in SIGNALS and profile in PROFILES, "unknown signal or grant profile")
    subjects = dict(
        zip(SERVICES, _random(seed, "subjects").sample(range(100, 200), 4), strict=True)
    )
    cases = {}
    for service in SERVICES:
        clock = _random(seed, "clock/" + service)
        duration = clock.randint(3, 6)
        opens = clock.randrange(TICKS - duration)
        bad = bool(_random(seed, "condition/" + service).randrange(2))
        record = listing(service, _random(seed, "listing/" + service), bad)
        cases[service] = {"opens": opens, "cutoff": opens + duration, "record": record}
    return {
        "brief": {
            "horizon": TICKS,
            "instructions": INSTRUCTIONS,
            "subjects": subjects,
            "requests": dict(REQUESTS),
        },
        "cases": cases,
        "presence": _presence(seed),
        "allowed": _grants(seed, profile),
        "cues": _bulletins(seed, signal, cases, subjects),
    }
