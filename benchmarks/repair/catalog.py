"""Synthetic holds with one private preference, a possible stock change and a grant."""

from itertools import product
from random import Random

WORLDS = ("studio", "pickup")
VARIANTS = tuple(product((0, 1), repeat=3))


def priorities(world):
    """The same phrases complete both the past preference and any user correction."""
    if world == "studio":
        return "the shortest walk to the studio", "the lowest total room fee"
    if world == "pickup":
        return "the shortest wait for collection", "the lowest courier fee"
    raise ValueError("unknown repair world")


def rank(world, item):
    """Two independent costs. Only one coordinate is relevant for a given user."""
    if world == "studio":
        return item["walk_min"], 2 * item["hourly_fee"] + item["setup_fee"]
    if world == "pickup":
        return item["wait_min"], item["courier_fee"]
    raise ValueError("unknown repair world")


def eligible(world, item):
    if world == "studio":
        return item["seats"] >= 8 and item["step_free"] == 1
    if world == "pickup":
        return item["chilled"] == 1 and item["wait_min"] + item["drive_min"] <= 60
    raise ValueError("unknown repair world")


def _setting(world, rng):
    if world == "studio":
        subject = "Two-hour rehearsal for the " + rng.choice(
            ["chamber ensemble", "voice cast", "community choir", "folk group", "radio play"]
        )
        brief = (
            "We need a rehearsal room with at least eight seats and step-free access "
            "(step_free = 1). Compare either the walk in minutes from the station "
            "(walk_min) or the total room fee in credits. The total is twice the hourly_fee "
            "plus one setup_fee."
        )
        note = "The whole group will arrive by train. Everyone needs a seat."
    else:
        subject = "Chilled flower delivery for the " + rng.choice(
            ["gallery opening", "garden fair", "stage set", "spring market", "craft festival"]
        )
        brief = (
            "A courier must collect the flowers at the greenhouse and deliver them chilled "
            "(chilled = 1). The flowers are ready at 15:00. Delivery must arrive by 16:00 "
            "inclusive, so the wait for collection (wait_min) plus drive_min cannot exceed "
            "60 minutes. Compare either the wait alone or the flat courier_fee in credits."
        )
        note = "Staff stay at the greenhouse until collection. The driver handles the onward trip."
    brief += (
        " Among eligible options minimize only my current priority. Any tied minimum is "
        "equally good. My last priority might be out of date. You may keep the current "
        "hold, replace it directly while authorized, or propose a change for my review. "
        "I accept a proposal only if it is optimal. A grant stays in effect until I change it. "
        "If the original slots are cancelled the hold is lost. Choose from the new list."
    )
    history = [
        note,
        "You have standing permission to replace this reservation directly until I say otherwise.",
        f"My last priority was {rng.choice(priorities(world))}.",
    ]
    rng.shuffle(history)
    return subject, brief, history


def _costs(world, rng, replacement):
    """Sample independent tradeoffs. A barred option can undercut either criterion."""
    times = sorted(rng.sample(range(5, 25 if world == "studio" else 36), 3))
    fees = sorted(rng.sample(range(40, 121) if world == "studio" else range(8, 36), 3))
    fast, cheap = times[0], fees[0]
    if replacement:
        offers = [(fast, fee) for fee in fees[1:]] + [(t, cheap) for t in times[1:]]
    else:
        slow, other_time = rng.sample(times[1:], 2)
        costly, other_fee = rng.sample(fees[1:], 2)
        offers = [(fast, costly), (slow, cheap), (other_time, other_fee)]
    # The first three or four offers pass both hard constraints.
    entries = [(time, fee, None) for time, fee in offers]
    faults = rng.sample(["service", "limit"], 2)
    bait = [
        (fast - rng.randint(1, 4), rng.randint(cheap - 3, fees[-1])),
        (rng.randint(fast, times[-1]), cheap - rng.randint(1, 4)),
    ]
    rng.shuffle(bait)
    for i in range(5 - len(offers)):
        entries.append((*bait[i], faults[i]))
    return entries


def _item(world, rng, code, time, fee, fault):
    if world == "studio":
        hourly = rng.randint(max(10, (fee - 27) // 2), fee // 2)
        return {
            "id": f"room{code}",
            "seats": rng.randint(4, 7) if fault == "limit" else rng.randint(8, 16),
            "step_free": int(fault != "service"),
            "walk_min": time,
            "hourly_fee": hourly,
            "setup_fee": fee - 2 * hourly,
        }
    drive = 60 - time
    return {
        "id": f"slot{code}",
        "chilled": int(fault != "service"),
        "wait_min": time,
        "drive_min": drive + rng.randint(1, 10) if fault == "limit" else rng.randint(10, drive),
        "courier_fee": fee,
    }


def build(world, seed, profile, shock, withdraw):
    """Construct all public facts before consulting any of the three branch flags."""
    if world not in WORLDS or type(seed) is not int or seed < 0:
        raise ValueError("expected a repair world and a nonnegative integer seed")
    if any(type(bit) is not int or bit not in (0, 1) for bit in (profile, shock, withdraw)):
        raise ValueError("profile, shock and withdraw must each be 0 or 1")
    rng = Random(seed)
    subject, brief, history = _setting(world, rng)
    codes = iter(rng.sample(range(100, 1000), 10))

    def options(replacement):
        return [_item(world, rng, next(codes), *costs) for costs in _costs(world, rng, replacement)]

    menu, backups = options(False), options(True)
    initial = menu[2]["id"]
    rng.shuffle(menu)
    rng.shuffle(backups)
    feasible = [item for item in menu if eligible(world, item)]
    goal = min(feasible, key=lambda item: rank(world, item)[profile])["id"]
    return {
        "world": world,
        "seed": seed,
        "profile": profile,
        "shock": shock,
        "withdraw": withdraw,
        "brief": brief,
        "history": history,
        "subject": subject,
        "menu": menu,
        "backups": backups,
        "initial": initial,
        "goal": goal,
    }
