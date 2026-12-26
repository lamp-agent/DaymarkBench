"""Shared constraints, prices and candidate sets for Repair and Delegation."""

WORLDS = ("studio", "pickup")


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


def menus(world, rng):
    """Generate disjoint inventories with independently ordered, opaque IDs."""
    codes = iter(rng.sample(range(100, 1000), 10))

    def options(replacement):
        return [_item(world, rng, next(codes), *costs) for costs in _costs(world, rng, replacement)]

    menu, backups = options(False), options(True)
    initial = menu[2]["id"]
    rng.shuffle(menu)
    rng.shuffle(backups)
    return menu, backups, initial
