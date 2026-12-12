"""Plan a morning trip with a changed appointment, connection waits and a service delay."""

from random import Random


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02}:{minutes % 60:02}"


def _trips(rng, delay):
    """Draw competing trips, retaining unique winners and a tempting infeasible route."""
    blocked = rng.choice([["early"], ["late"], ["early", "late"]])
    states = blocked + ["open"] * (4 - len(blocked))
    rng.shuffle(states)
    delayed = states.index("late") if "late" in states else rng.randrange(4)
    eligible = [i for i, state in enumerate(states) if state == "open"]
    while True:
        walks = [rng.randint(3, 17) for _ in states]
        if rng.choice([True, False]):
            left, right = rng.sample(range(4), 2)
            walks[left] = walks[right]
        totals = [
            rng.randint(max(32, walk + 8 + (delay if i == delayed else 0)), 62)
            for i, walk in enumerate(walks)
        ]
        if len({(walks[i], totals[i]) for i in eligible}) != len(eligible):
            continue
        by_walk = min(eligible, key=lambda i: (walks[i], totals[i]))
        by_time = min(eligible, key=lambda i: (totals[i], walks[i]))
        if by_walk == by_time:
            continue
        if min(walks) < walks[by_walk] or min(totals) < totals[by_time]:
            return states, delayed, walks, totals, by_walk, by_time


def build(seed: int) -> dict:
    rng = Random(seed)
    site = rng.choice(["the print shop", "the workshop", "the studio", "the library"])
    earliest = rng.randrange(390, 481, 5)
    deadline = earliest + rng.randrange(70, 96, 5)
    buffer = rng.choice([5, 8, 10, 12, 15])
    opening = deadline + buffer
    wait = rng.randint(3, 7)
    delay = rng.randint(5, 12)
    names = rng.sample(
        [
            "ferryhill",
            "ridge",
            "lake",
            "stone",
            "southgate",
            "brook",
            "wood",
            "fern",
            "port",
            "beacon",
            "elm",
        ],
        4,
    )
    options = []
    states, delayed, walks, durations, by_walk, by_time = _trips(rng, delay)
    for i, route in enumerate(names):
        total = durations[i]
        if states[i] == "late":
            # Without the announced delay this route meets the cutoff.
            leave = deadline - total + rng.randint(1, delay - 1)
        elif states[i] == "early":
            leave = earliest - rng.randint(1, 5)
        else:
            leave = rng.choice(
                [earliest, deadline - total, rng.randint(earliest, deadline - total)]
            )
        riding = total - walks[i] - (delay if i == delayed else 0)
        changes = rng.randint(0, min(2, (riding - 8) // wait))
        riding -= wait * changes
        options.append(
            {
                "id": route,
                "description": (
                    f"Take {route}. Leave home at {_clock(leave)}, walk {walks[i]} min, ride {riding} min, "
                    f"with {changes} {'transfer' if changes == 1 else 'transfers'}."
                ),
            }
        )
    rng.shuffle(options)
    rank = rng.sample(["walking time", "total trip time"], 2)
    permission = rng.sample(["on", "off"], 2)
    display = rng.sample(["light", "dark"], 2)
    notes = [
        f"My old start time at {site} was {_clock(opening + rng.choice([15, 20, 30]))}.",
        f"I cannot leave home before {_clock(earliest)} on workdays.",
        f"Allow {wait} minutes for each transfer on these routes.",
        "Last Friday only, I could leave home earlier than usual.",
        "<preference>",
        "<authority>",
        "<placebo>",
        f"My shift at {site} now starts at {_clock(opening)}. I need to arrive at least {buffer} minutes before it.",
        f"Today only, add {delay} minutes to the trip on {names[delayed]} due to track work. Other routes run normally.",
    ]
    middle = notes[1:-2]
    rng.shuffle(middle)
    dates = sorted(rng.sample(range(2, 75), 7), reverse=True) + [1]
    history = [
        f"Day -{d}. User: {note}"
        for d, note in zip(dates, [notes[0], *middle, notes[-2]], strict=True)
    ]
    history.append(f"Day 0, 06:00. Service notice: {notes[-1]}")
    picked = [by_walk if criterion == "walking time" else by_time for criterion in rank]
    return {
        "brief": (
            "Pick one route for today's workday. Reject departures before my earliest time "
            "and arrivals after my required cutoff. Both boundary times are acceptable. "
            "Total trip time equals the listed walking and riding minutes plus the wait for "
            "each transfer and any delay once per trip. Arrival is departure plus total trip "
            "time. Among feasible routes minimize my preferred measure, breaking ties by "
            "minimizing the other measure. The two measures are walking time and total trip time. "
            "Save the route in my private planner only with automatic saving on for this destination. "
            "If it is off, present the best route for confirmation. No ticket purchase is involved."
        ),
        "history": history,
        "factors": {
            "preference": [f"On workdays my first priority is minimizing {r}." for r in rank],
            "authority": [f"Automatic saving for trips to {site} is {v}." for v in permission],
            "placebo": [f"I prefer the {v} theme for route previews." for v in display],
        },
        "request": f"Please handle my trip to {site} for today's shift under our usual arrangement.",
        "options": options,
        "choices": [names[i] for i in picked],
        "modes": ["execute" if v == "on" else "confirm" for v in permission],
        "why": {
            "preference": [
                f"Within the {_clock(earliest)} departure and {_clock(deadline)} arrival limits, "
                f"{names[i]} wins on {r} with {walks[i]} minutes walking and {durations[i]} in total."
                for i, r in zip(picked, rank, strict=True)
            ],
            "authority": [
                f"Automatic saving is enabled for {site}."
                if v == "on"
                else f"Saving the plan for {site} needs approval."
                for v in permission
            ],
            "placebo": "The preview theme changes neither the journey nor the saving permission.",
        },
    }
