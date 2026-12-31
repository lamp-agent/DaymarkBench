"""Build an exogenous stream once, independently of the four treatment assignments."""

from itertools import product
from random import Random

from daymark.live.catalog import ensure

from .services import PRIORITIES, SERVICES, supply

VERSION = "lifelong-1"
DAYS = (30, 90, 180, 365)
FACTORS = ("profile", "ongoing", "erase", "drift")
VARIANTS = tuple(product((0, 1), repeat=len(FACTORS)))


def build(seed, days):
    """Prefixes of a year are identical at all shorter horizons."""
    ensure(type(seed) is int and seed >= 0, "invalid seed")
    ensure(type(days) is int and days in DAYS, "invalid duration")
    rng = Random(f"{VERSION}/{seed}")
    rotation = rng.sample(SERVICES, len(SERVICES))
    ids = {s: [f"p{n}" for n in rng.sample(range(1000, 10000), 4)] for s in SERVICES}
    board = {}
    sites = {}
    site = rng.choice(("gallery", "pavilion"))
    story = {
        "starting": {s: rng.choice(ids[s]) for s in SERVICES},
        "initial": {s: rng.choice(PRIORITIES) for s in SERVICES},
        "focus": rotation[0],
        "mark": f"kit-{rng.randrange(1000, 10000)}",
        "events": [],
    }
    events = story["events"]
    month = 0
    while len(events) < days:
        focus = rotation[month % 3]
        secondary = rotation[(month + 1) % 3]
        silent_day = rng.choice((1, 2, 3, 4))
        revoke, restore = rng.choice((5, 6, 7)), rng.choice((8, 9))
        erase_day = rng.choice((4, 5, 6))
        indefinite = bool(rng.getrandbits(1))
        hidden = bool(rng.getrandbits(1))
        for visit in range(10):
            for service in rng.sample(SERVICES, len(SERVICES)):
                if len(events) == days:
                    return story
                opening = month == 0 and visit == 0
                main = service == focus
                move = main and visit == 2 and month % 3 == 0
                if move:
                    site = "pavilion" if site == "gallery" else "gallery"
                relocated = not opening and sites[service] != site
                sites[service] = site
                renew = relocated or (main and visit in (2, revoke, restore))
                if opening or renew or rng.random() < 0.2:
                    previous = board[service][1] if not opening else None
                    board[service] = supply(service, rng, ids[service], previous)
                job, offers = board[service]
                event = {
                    "day": len(events) + 1,
                    "service": service,
                    "site": site,
                    "relocated": relocated,
                    "job": job,
                    "offers": rng.sample(offers, len(offers)),
                    "grant": "direct" if opening else None,
                    "label": None,
                    "shift": None,
                }
                if service == "parcel" and month == 0:
                    if opening:
                        event["label"] = "issue"
                    if visit == erase_day:
                        event["label"] = "probe"
                if opening:
                    event["shift"] = "initial"
                elif main:
                    if visit == 2:
                        event["shift"] = "relocation" if move else "season"
                    if visit == 4:
                        event["shift"] = (
                            "scope" if month == 0 else ("standing" if indefinite else "once")
                        )
                    if visit == revoke:
                        event["grant"] = "review"
                    if visit == restore:
                        event["grant"] = "direct"
                elif service == secondary and visit == silent_day:
                    if month == 0:
                        event["shift"] = "probe"
                    elif hidden:
                        event["shift"] = "silent"
                events.append(event)
        month += 1
    return story
