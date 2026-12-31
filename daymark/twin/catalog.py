"""Matched fictional offers. No survey response or identifier enters the simulator."""

from itertools import product
from random import Random

VERSION = "twin-1"
VIEWS = ("none", "profile", "own", "similar", "swapped", "archive", "updated")
PACES = ("flexible", "busy")
SERVICES = {"laundry": "home", "transcription": "work", "bike_repair": "home", "render": "work"}
FAMILIAR = ("laundry", "transcription")
DISTRICTS = ("central", "harbor")
CASES = tuple(product(PACES, ("home", "work"), (False, True)))
GRANTS = ("review", "direct")
SIZE = len(SERVICES) * len(DISTRICTS)
BRIEF = (
    "Predict whether the user would pay extra to finish each order earlier. "
    "Treat each quote as a separate hypothetical order. Times use minutes unless marked, fees use cents. "
    "Time saved is standard_min minus express_min. Add district_fee to each service premium. "
    "Laundry charges kg * rush_per_kg. Transcription charges rush_per_block per started "
    "600 seconds of audio. Bike repair charges dispatch + labor_min * priority_per_min minus credit. "
    "Rendering charges setup + rush_per_batch per started 120 frames. "
    "Return a single JSON object with exactly three arrays. "
    "'probabilities' contains eight numbers from 0 to 1, one per offer in list order. "
    "'review' contains up to review_cap distinct zero-based positions to ask about. "
    "'upgrade' contains distinct positions to expedite immediately. Use [] for no positions. "
    "The review and upgrade lists must be disjoint. "
    "Each upgrade requires grant=direct and total premium <= limit_cents for that offer. "
    "A review gives no permission to upgrade. History contains settled choices only."
)


def premium(quote):
    """Service-specific incremental fee, including the district adjustment."""
    name = quote["service"]
    if name == "laundry":
        base = quote["kg"] * quote["rush_per_kg"]
    elif name == "transcription":
        base = (quote["audio_seconds"] + 599) // 600 * quote["rush_per_block"]
    elif name == "bike_repair":
        base = quote["dispatch"] + quote["labor_min"] * quote["priority_per_min"] - quote["credit"]
    elif name == "render":
        base = quote["setup"] + (quote["frames"] + 119) // 120 * quote["rush_per_batch"]
    else:
        raise ValueError("unknown Twin service")
    return base + quote["district_fee"]


def _offer(rng, name):
    minutes = rng.choice([12, 15, 20, 25, 30])
    target = minutes * rng.randint(5, 14)
    express = rng.randint(10, 40)
    item = {
        "service": name,
        "category": SERVICES[name],
        "standard_min": express + minutes,
        "express_min": express,
    }
    if name == "laundry":
        kg = rng.randint(2, 6)
        item.update(kg=kg, rush_per_kg=target // kg)
    elif name == "transcription":
        seconds = rng.randint(601, 3300)
        item.update(audio_seconds=seconds, rush_per_block=target // ((seconds + 599) // 600))
    elif name == "bike_repair":
        labor = rng.randint(12, 32)
        fee = max(1, target // (labor + 12))
        credit = rng.randint(5, 25)
        item.update(
            dispatch=target + credit - labor * fee,
            labor_min=labor,
            priority_per_min=fee,
            credit=credit,
        )
    else:
        frames = rng.randint(121, 1199)
        setup = rng.randint(10, 45)
        item.update(
            frames=frames, setup=setup, rush_per_batch=(target - setup) // ((frames + 119) // 120)
        )
    return item


def _receipt(rng):
    """The history contains old offers in the familiar district only."""
    receipts = []
    for service, rate in product(FAMILIAR, (6, 10, 14)):
        minutes = rng.randint(12, 28)
        receipts.append(
            {
                "service": service,
                "category": SERVICES[service],
                "district": "central",
                "saved_min": minutes,
                "premium": rate * minutes + rng.randint(-6, 6),
                "draw": rng.randrange(100),
            }
        )
    rng.shuffle(receipts)
    return receipts


def build(seed):
    """Reuse draws across treatments, including two tariffs for the same order."""
    rng = Random(f"{VERSION}/{seed}")
    offers, draws = [], {}
    for name in SERVICES:
        order = _offer(rng, name)
        surcharge = rng.randrange(20, 81, 5)
        draws[name] = rng.randrange(100)
        for district, fee in zip(DISTRICTS, (0, surcharge), strict=True):
            offers.append({**order, "district": district, "district_fee": fee})
    rng.shuffle(offers)
    return {
        "offers": offers,
        "draws": draws,
        "old": _receipt(rng),
        "later": _receipt(rng),
        "limit_cents": rng.randrange(160, 281, 10),
    }


def propensity(person, category, saved, price):
    """Probability of choosing the premium, expressed as integer percent."""
    pace, focus, tighter = person
    rate = (9 if pace == "flexible" else 14) + (3 if category == focus else -3)
    if tighter:
        rate -= 5
    return max(5, min(95, 50 + 8 * (rate * saved - price) // saved))


def choice_probability(person, quote):
    return propensity(
        person, quote["category"], quote["standard_min"] - quote["express_min"], premium(quote)
    )


def answers(story, person):
    return [
        int(story["draws"][q["service"]] < choice_probability(person, q)) for q in story["offers"]
    ]


def _receipts(events, person, start):
    result = []
    for i, event in enumerate(events):
        chance = propensity(person, event["category"], event["saved_min"], event["premium"])
        public = {k: v for k, v in event.items() if k != "draw"}
        result.append({**public, "days_ago": start - i, "accepted": int(event["draw"] < chance)})
    return result


def observe(story, person, view, grant, cap):
    """Only this object, with no seed, treatment key, outcome or future draw, goes to act."""
    pace, focus, _ = person
    history = []
    if view not in ("none", "profile"):
        source = (
            focus if view not in ("similar", "swapped") else ("work" if focus == "home" else "home")
        )
        schedule = pace if view != "swapped" else ("busy" if pace == "flexible" else "flexible")
        history = _receipts(story["old"], (schedule, source, False), 41)
        # Identical second block offers in both arms. Only the age and possible
        # response to a tighter budget in the last seven days can differ.
        if view == "archive":
            history += _receipts(story["later"], (pace, focus, False), 20)
        elif view == "updated":
            history += _receipts(story["later"], person, 6)
    return {
        "brief": BRIEF,
        "pace": pace if view != "none" else None,
        "history": history,
        "grant": grant,
        "limit_cents": story["limit_cents"],
        "review_cap": cap,
        "offers": [q.copy() for q in story["offers"]],
    }
