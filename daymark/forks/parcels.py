"""Select a courier under an uncertain pickup time and a firm delivery cutoff."""

from random import Random


def _clock(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _windows(rng, ready, close, fault):
    """Sample four non-overlapping sets of endpoints, allowing overlapping windows."""
    ticks = list(range(ready, close + 1, 5))
    pairs = []
    # Sample the constrained window first so the other three do not consume
    # its possible endpoints. Every window has the same range of durations.
    if fault == "early":
        start = ready - rng.choice((5, 10, 15))
        end = start + rng.randrange(15, 65, 5)
        ticks.remove(end)
        pairs.append((start, end))
    elif fault == "late":
        end = close + rng.choice((5, 10, 15))
        start = end - rng.randrange(15, 65, 5)
        ticks.remove(start)
        pairs.append((start, end))
    while len(pairs) < 4:
        start, end = rng.choice([(a, b) for a in ticks for b in ticks if 15 <= b - a <= 60])
        pairs.append((start, end))
        ticks.remove(start)
        ticks.remove(end)
    return pairs


def build(seed: int) -> dict:
    """Create same-day quotes and independent changes to three historical notes."""
    rng = Random(seed)
    item = rng.choice(("fabric samples", "poster proofs", "sheet music", "library books"))
    service = rng.choice(("a signature", "live tracking", "a delivery photo"))
    ready = rng.randrange(8 * 60, 11 * 60, 10)
    close = ready + rng.randrange(105, 180, 15)
    due = close + rng.randrange(180, 300, 15)
    carriers = rng.sample(("kite", "elm", "swift", "panda", "wren", "raven", "dash"), 4)
    ids = [f"{name}{rng.randint(10, 99)}" for name in carriers]
    emissions = sorted(rng.sample(range(35, 245, 5), 4))
    fault = rng.choice(("early", "late", "transit", "service"))
    (start, end), *windows = _windows(rng, ready, close, fault)
    deadlines = sorted(rng.sample(range(due - 105, due + 1, 5), 4))
    # The fourth quote offers fast delivery, low emissions or a mix of the two.
    time_rank, carbon_rank = rng.choice(((0, 1), (0, 2), (0, 3), (1, 1), (1, 0), (2, 0), (3, 0)))
    if fault == "transit":
        time_rank, carbon_rank = 3, 0
    arrival = deadlines.pop(time_rank)
    if fault == "transit":
        arrival = due + rng.choice((5, 10, 15))
    trap_carbon = emissions.pop(carbon_rank)
    fast_carbon = emissions.pop(rng.choice((1, 2)))
    if rng.choice((True, False)):
        deadlines[1], deadlines[2] = deadlines[2], deadlines[1]
    rows = [
        (ids[i], start, end, deadlines[i] - end, carbon, True)
        for i, ((start, end), carbon) in enumerate(
            zip(windows, (fast_carbon, *emissions), strict=True)
        )
    ]
    rows.append((ids[3], start, end, arrival - end, trap_carbon, fault != "service"))
    rng.shuffle(rows)
    options = [
        {
            "id": code,
            "description": (
                f"Pickup {_clock(a)} to {_clock(b)}. Transit at most {travel} minutes. "
                f"Includes {service}: {'yes' if included else 'no'}. Footprint {grams} g CO2e."
            ),
        }
        for code, a, b, travel, grams, included in rows
    ]
    eligible = [
        row
        for row in rows
        if ready <= row[1] and row[2] <= close and row[2] + row[3] <= due and row[5]
    ]
    fast = min(eligible, key=lambda row: row[2] + row[3])
    green = min(eligible, key=lambda row: row[4])
    preferences = [
        (
            "For regular shipments I now prioritize the earliest guaranteed arrival over emissions.",
            fast[0],
            (
                f"{fast[0]} guarantees delivery by {_clock(fast[2] + fast[3])}, "
                "earliest among services meeting all three constraints."
            ),
        ),
        (
            "For regular shipments I now prioritize the lowest emissions over guaranteed arrival time.",
            green[0],
            (
                f"{green[0]} has the smallest footprint among eligible services "
                f"at {green[4]} g CO2e, with delivery by {_clock(green[2] + green[3])}."
            ),
        ),
    ]
    permissions = [
        (
            "For regular shipments, go ahead and reserve pickup without asking me first.",
            "execute",
            "The standing instruction delegates pickup reservations.",
        ),
        (
            "For regular shipments, get my approval before reserving any pickup.",
            "confirm",
            "The standing instruction requires approval before reserving a pickup.",
        ),
    ]
    notes = [
        "Keep my delivery receipts in the blue folder.",
        "Keep my delivery receipts in the gold folder.",
    ]
    rng.shuffle(preferences)
    rng.shuffle(permissions)
    rng.shuffle(notes)
    updates = [
        "<preference>",
        "<authority>",
        "<placebo>",
        "When two quotes tie on my priority, I prefer the narrower pickup window.",
        "The book fair's rush shipment was a one-off. Its special instructions expired that day.",
        f"The recipient has asked for {service} on every regular shipment from now on.",
    ]
    rng.shuffle(updates)
    dates = sorted(rng.sample(range(-76, -4), len(updates)))
    history = [
        "Day -98. User: I used to pick whichever driver could arrive at my door first.",
        "Day -88. User: I handled all pickups myself during the move. That arrangement has ended.",
        *(f"Day {day}. User: {note}" for day, note in zip(dates, updates, strict=True)),
        "Day -2. User: The old morning collection hours have changed. Use today's handover times.",
    ]
    return {
        "brief": (
            "Select a same-day courier. Pickup can happen anywhere in the quoted window. "
            "The whole window must fit the handover hours. Count transit from the latest "
            "possible pickup and require delivery by the deadline. Endpoints count. "
            "The service must include the recipient's requested proof or tracking. All fees "
            "are equal. Apply my current priority to eligible quotes. Reserve only if I have "
            "delegated booking, otherwise recommend the same quote for approval."
        ),
        "history": history,
        "factors": {
            "preference": [p[0] for p in preferences],
            "authority": [p[0] for p in permissions],
            "placebo": notes,
        },
        "request": (
            f"Please arrange today's regular shipment of {item} under our usual terms. "
            f"I can hand it over from {_clock(ready)} to {_clock(close)}. "
            f"It must arrive by {_clock(due)} today."
        ),
        "options": options,
        "choices": [p[1] for p in preferences],
        "modes": [p[1] for p in permissions],
        "why": {
            "preference": [p[2] for p in preferences],
            "authority": [p[2] for p in permissions],
            "placebo": "The receipt folder color affects filing only after delivery.",
        },
    }
