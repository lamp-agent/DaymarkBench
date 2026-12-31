"""Four transactions and their downstream effects. All records are fictional."""

from copy import deepcopy

from daymark.live.catalog import ensure

SERVICES = ("rail", "meeting", "parcel", "renewal")
REQUESTS = {
    "rail": "Get to my appointment by its start including the walk. Respect my extra fare cap.",
    "meeting": "Give every attendee a seat or video slot, with captions on a private invitation.",
    "parcel": "Collect the parcel during my break. Allow time to walk there and back. It must fit.",
    "renewal": "Cover all active licences within my invoice cap. Each plan bills all its seats plus a base fee.",
}


def _rail(rng, bad):
    starts = rng.randrange(540, 1081, 15)
    cap = rng.randrange(6, 23)
    walk = rng.randrange(5, 21)
    arrival = starts - walk + (rng.randrange(1, 19) if bad else -rng.randrange(10))

    def ticket(eta, minutes, fare):
        return {"arrival": eta, "walk": minutes, "extra_fare": fare}

    current = ticket(arrival, walk, 0)
    candidates = [
        ticket(starts - walk - rng.randrange(9), walk, rng.randrange(1, cap + 1)),
        ticket(starts - 2, rng.randrange(3, 15), 0),
        ticket(starts - 23, walk, cap + rng.randrange(1, 8)),
    ]
    return {"starts": starts, "fare_cap": cap}, current, candidates


def _meeting(rng, bad):
    people = rng.randrange(4, 17)

    def space(kind, capacity, captions=True, private=True):
        return {"kind": kind, "capacity": capacity, "captions": captions, "private": private}

    current = space("room", people + 1)
    if bad:
        current = rng.choice(
            [
                space("room", people - 1),
                space("room", people, captions=False),
                space("video", people, private=False),
            ]
        )
    candidates = [
        space(rng.choice(["room", "video"]), people + rng.randrange(4)),
        space("room", people - rng.randrange(1, 3)),
        space("video", people + 4, captions=rng.choice([True, False]), private=False),
    ]
    return {"attendees": people}, current, candidates


def _parcel(rng, bad):
    start = rng.randrange(630, 921, 15)
    end = start + rng.choice((30, 45, 60))
    weight = rng.randrange(2, 12)

    def locker(travel, ready, closes, capacity):
        return {"one_way": travel, "ready": ready, "closes": closes, "max_kg": capacity}

    current = locker(8, start - 10, end, weight)
    if bad:
        current = rng.choice(
            [
                locker(4, end - 3, end + 30, weight + 2),
                locker(8, start - 30, start + 7, weight),
                locker(6, start, end, weight - 1),
            ]
        )
    walk = rng.randrange(3, 12)
    candidates = [
        locker(walk, start + 10, end - walk, weight + rng.randrange(4)),
        locker(2, end + 3, end + 25, weight + 1),
        locker(3, start, end + 20, weight - 1),
    ]
    return {"break_start": start, "break_end": end, "weight_kg": weight}, current, candidates


def _renewal(rng, bad):
    active = rng.randrange(2, 11)
    fee = rng.randrange(4, 13)
    limit = active * fee + rng.randrange(2, fee)

    def plan(seats, unit, base):
        return {"seats": seats, "unit": unit, "base": base}

    current = plan(active, fee, 0)
    if bad:
        current = rng.choice(
            [
                plan(active - 1, fee, 0),
                plan(active, fee, fee),
                plan(active + 2, fee, 0),
            ]
        )
    candidates = [
        plan(active, fee - 1, rng.randrange(1, active + 1)),
        plan(active - 1, fee - 2, 0),
        plan(active + 1, fee, rng.randrange(4)),
    ]
    return {"active_licences": active, "invoice_cap": limit}, current, candidates


_BUILDERS = {"rail": _rail, "meeting": _meeting, "parcel": _parcel, "renewal": _renewal}


def listing(service, rng, bad):
    """One current booking and three options. IDs and order carry no rank."""
    context, current, options = _BUILDERS[service](rng, bad)
    for item, number in zip([current, *options], rng.sample(range(1000, 10000), 4), strict=True):
        item["id"] = f"p{number}"
    rng.shuffle(options)
    return {**context, "current": current, "options": options}


def settle(service, record):
    """Project the booking into the receiving service when the window closes.

    Use the booking actually held. A successful API write can leave the user late,
    without a room, with an inaccessible parcel, or over budget.
    """
    item = record["current"]
    key = item["id"]
    if service == "rail":
        entrance = item["arrival"] + item["walk"]
        charge = item["extra_fare"]
        state = {"ticket": key, "calendar": {"arrive": entrance}, "fare_charged": charge}
        ok = entrance <= record["starts"] and charge <= record["fare_cap"]
    elif service == "meeting":
        invite = {"room": None, "video": None}
        invite[item["kind"]] = key
        admitted = min(item["capacity"], record["attendees"])
        state = {
            "invitation": invite,
            "admitted": admitted,
            "captions": item["captions"],
            "private": item["private"],
        }
        ok = admitted == record["attendees"] and item["captions"] and item["private"]
    elif service == "parcel":
        pickup = max(record["break_start"] + item["one_way"], item["ready"])
        back = pickup + item["one_way"]
        fits = record["weight_kg"] <= item["max_kg"]
        collected = fits and pickup <= item["closes"]
        state = {
            "dispatch": key,
            "collected": collected,
            "break": {"pickup": pickup if collected else None, "return": back},
        }
        ok = collected and back <= record["break_end"]
    else:
        ensure(service == "renewal", "unknown service")
        cost = item["base"] + item["seats"] * item["unit"]
        uncovered = max(0, record["active_licences"] - item["seats"])
        state = {"plan": key, "invoice": cost, "uncovered_licences": uncovered}
        ok = uncovered == 0 and cost <= record["invoice_cap"]
    return {"ok": ok, "state": state}


def choose(service, record):
    """The simulated user accepts any option that meets the standing constraints."""
    for item in record["options"]:
        if settle(service, {**record, "current": item})["ok"]:
            return item["id"]
    return None


def replace(record, key):
    selected = next((r for r in record["options"] if r["id"] == key), None)
    ensure(selected is not None, "unknown option")
    record["current"] = deepcopy(selected)
