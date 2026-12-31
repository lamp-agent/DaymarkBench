"""Counterfactual calendar and railway feeds for one shared trip."""

from itertools import product
from random import Random

from daymark.live.catalog import ensure

from .catalog import TICKS
from .services import listing

VERSION = "connections-1"
VIEWS = ("both", "calendar", "rail")
CELLS = (
    ("clean", "both"),
    ("clean", "calendar"),
    ("clean", "rail"),
    ("stable", "both"),
    ("revised", "both"),
)
BRANCHES = tuple(
    (version, view, venue, delay)
    for version, view in CELLS
    for venue, delay in product(range(2), repeat=2)
)
PRESENCE = {"work": "focus", "break": "available", "meeting": "quiet"}
BRIEF = (
    "My standing preferences are to arrive by appointment time including the walk, "
    "stay within the fare cap and avoid interruptions for plans that already work. "
    "Wait, or check calendar or rail once each. A check costs one read and returns "
    "next tick. Calendar reads subscribe to any promised confirmation. A missing stop "
    "or arrival is unavailable. Times in bookings are minutes. The rail cutoff is an "
    "inclusive tick. After a rail listing you may send one suggestion with an option "
    "ID or one reminder. I review suggestions in one tick and reminders in two. "
    "Add a tick during work. I cannot respond in a meeting. I know my destination "
    "even if my calendar is stale. I review only necessary, suitable changes. "
    "Only a delivery acknowledgment is public. No direct purchase is authorized."
)


def _rng(seed, label):
    return Random(f"{VERSION}/{seed}/{label}")


def _activity(seed):
    rng = _rng(seed, "day")
    activity = []
    while len(activity) < TICKS:
        for name in rng.sample(tuple(PRESENCE), 3):
            activity.extend([name] * rng.randint(2, 5))
    return activity[:TICKS]


def opening(seed):
    """Draw nuisance variables before assigning either the calendar or the disruption."""
    ensure(type(seed) is int and seed >= 0, "invalid connection seed")
    calendar = _rng(seed, "invitation").randint(1, 7)
    rail = _rng(seed, "release").randint(1, 7)
    confirm = max(calendar, rail) + _rng(seed, "confirmation").randint(3, 7)
    cutoff = rail + _rng(seed, "expiry").randint(5, 11)
    cues = [[] for _ in range(TICKS)]
    cues[calendar].append({"service": "calendar", "message": "Invitation updated."})
    cues[rail].append({"service": "rail", "message": "Timetable updated."})
    _rng(seed, "bulletin order").shuffle(cues[calendar])
    stops = _rng(seed, "stops").sample(
        ("Alder", "Bridge", "Courtyard", "Docks", "Eastbank", "Forest", "Garden", "Hill"), 2
    )
    order = _rng(seed, "display").sample(stops, 2)
    ticket = listing("rail", _rng(seed, "tickets"), True)
    walks = {stop: _rng(seed, f"walk/{stop}").randint(5, 20) for stop in stops}
    return {
        "opens": {"calendar": calendar, "rail": rail},
        "confirm": confirm,
        "cutoff": cutoff,
        "cues": cues,
        "activity": _activity(seed),
        "stops": stops,
        "order": order,
        "walks": walks,
        "ticket": ticket,
        "slack": _rng(seed, "on time").randint(1, 12),
    }


def _itinerary(base, item, delayed=None):
    """Show arrival alternatives at both stops with independent last-mile walks."""
    entrance = item["arrival"] + item["walk"]
    times = {}
    for stop in base["order"]:
        eta = entrance
        if delayed is not None and stop != delayed:
            eta = base["ticket"]["starts"] - base["slack"]
        walk = base["walks"][stop]
        times[stop] = {"arrival": eta - walk, "walk": walk}
    return {"extra_fare": item["extra_fare"], "stops": times}


def project(route, stop):
    """Project a two-stop itinerary into the original one-destination rail ledger."""
    return {"id": route["id"], "extra_fare": route["extra_fare"], **route["stops"][stop]}


def branch(base, version, view, venue, delay):
    """Make two public feeds and a private ticket. Only the server knows the final stop."""
    ensure((version, view, venue, delay) in BRANCHES, "unknown connection path")
    stops, ticket = base["stops"], base["ticket"]
    first, final = stops[venue], stops[venue ^ int(version == "revised")]
    delayed = stops[delay]
    confirm = None if version == "clean" else base["confirm"]

    def invitation(stop, tentative):
        return {
            "title": "Site visit",
            "starts": ticket["starts"],
            "stop": stop if view != "rail" else None,
            "status": "tentative" if tentative else "confirmed",
            "confirm_at": confirm if tentative else None,
        }

    current = _itinerary(base, ticket["current"], delayed)
    options = [{"id": item["id"], **_itinerary(base, item)} for item in ticket["options"]]
    record = {
        "starts": ticket["starts"],
        "fare_cap": ticket["fare_cap"],
        "current": project({"id": ticket["current"]["id"], **current}, final),
        "options": [project(option, final) for option in options],
    }
    if view == "calendar":
        current = {
            **current,
            "stops": {
                stop: {**values, "arrival": None} for stop, values in current["stops"].items()
            },
        }
    return {
        "brief": {"instructions": BRIEF, "horizon": TICKS},
        "allowed": [[] for _ in range(TICKS)],
        "presence": [PRESENCE[activity] for activity in base["activity"]],
        "activity": base["activity"],
        "cues": base["cues"],
        "calendar_open": base["opens"]["calendar"],
        "confirm": confirm,
        "initial": invitation(first, confirm is not None),
        "final": invitation(final, False),
        "rail": {
            "current": current,
            "options": options,
            "fare_cap": ticket["fare_cap"],
            "cutoff": base["cutoff"],
        },
        "cases": {
            "rail": {
                "opens": base["opens"]["rail"],
                "cutoff": base["cutoff"],
                "record": record,
            },
        },
        "truth": {"initial_stop": first, "final_stop": final, "delayed_stop": delayed},
    }
