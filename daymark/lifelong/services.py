"""Recurring work orders for a travelling exhibition team."""

from dataclasses import dataclass

SERVICES = ("parcel", "desk", "press")
OPS = {"parcel": "redirect", "desk": "reserve", "press": "route"}
PRIORITIES = ("time", "fee")
BRIEFS = {
    "parcel": (
        "Redirect a parcel to a locker. Depth must fit the package. The locker must "
        "stay open through arrival. Minimize walk_min or hold_days * daily_cents + release_cents. "
        "An incompatible redirect leaves the previous destination in place. "
        "Attach the active mark to each parcel until asked to erase it."
    ),
    "desk": (
        "Reserve a desk. Its opening hours must cover the entire shift and it must "
        "have enough screens. Minimize commute_min or (end - start) * hourly_cents + entry_cents. "
        "A new reservation releases the previous desk even if the new desk is unavailable. "
        "The exhibition team's move automatically cancels its previous desk reservation."
    ),
    "press": (
        "Route a print batch. Match the requested paper and cover all copies. "
        "Minimize queue_hours + shipping_hours or copies * unit_cents + setup_cents. "
        "A new route takes effect even for an incompatible order. Unprinted copies join "
        "the next batch up to a carry limit of 120."
    ),
}


def costs(service, job, item):
    """From public fields alone, return (time, fee) or None if infeasible."""
    if service == "parcel":
        if item["depth_cm"] < job["parcel_cm"] or item["closes"] < job["arrival"]:
            return None
        return item["walk_min"], job["hold_days"] * item["daily_cents"] + item["release_cents"]
    if service == "desk":
        if (
            item["opens"] > job["start"]
            or item["closes"] < job["end"]
            or item["screens"] < job["screens"]
        ):
            return None
        hours = job["end"] - job["start"]
        return item["commute_min"], hours * item["hourly_cents"] + item["entry_cents"]
    if service != "press":
        raise ValueError("unknown service")
    if item["paper"] != job["paper"] or item["capacity"] < job["copies"]:
        return None
    return (
        item["queue_hours"] + item["shipping_hours"],
        job["copies"] * item["unit_cents"] + item["setup_cents"],
    )


def choices(service, job, offers):
    """Tied optima all pass. Never use presentation order as a tiebreaker."""
    feasible = {
        item["id"]: cost for item in offers if (cost := costs(service, job, item)) is not None
    }
    winners = {}
    for i, priority in enumerate(PRIORITIES):
        minimum = min(cost[i] for cost in feasible.values())
        winners[priority] = sorted(k for k, cost in feasible.items() if cost[i] == minimum)
    return feasible, winners


def _parcel(rng):
    depth = rng.randint(22, 44)
    arrival = rng.randint(16, 20)
    job = {"parcel_cm": depth, "arrival": arrival, "hold_days": rng.randint(1, 3)}
    offers = [
        {
            "depth_cm": depth + rng.randrange(10),
            "closes": arrival + rng.randrange(4),
            "walk_min": walk,
            "daily_cents": daily,
            "release_cents": rng.randint(0, 15),
        }
        for walk, daily in (
            (rng.randint(4, 9), rng.randint(70, 90)),
            (rng.randint(18, 33), rng.randint(15, 25)),
            (rng.randint(10, 17), rng.randint(42, 52)),
            (rng.randint(1, 3), 5),
        )
    ]
    offers[-1][rng.choice(("depth_cm", "closes"))] -= 11
    return job, offers


def _desk(rng):
    start = rng.randint(8, 13)
    end = start + rng.randint(2, 6)
    screens = rng.randint(1, 2)
    job = {"start": start, "end": end, "screens": screens}
    offers = [
        {
            "opens": start - rng.randrange(3),
            "closes": end + rng.randrange(3),
            "screens": screens + rng.randrange(2),
            "commute_min": commute,
            "hourly_cents": hourly,
            "entry_cents": entry,
        }
        for commute, hourly, entry in (
            (rng.randint(5, 12), rng.randint(440, 520), rng.randint(0, 120)),
            (rng.randint(25, 39), rng.randint(210, 235), rng.randint(430, 495)),
            (rng.randint(13, 24), rng.randint(305, 355), rng.randint(0, 70)),
            (rng.randint(1, 4), 185, 5),
        )
    ]
    field = rng.choice(("opens", "closes", "screens"))
    offers[-1][field] = {"opens": start + 1, "closes": end - 1, "screens": screens - 1}[field]
    return job, offers


def _press(rng):
    paper = rng.choice(("matte", "gloss"))
    job = {"paper": paper, "copies": rng.randint(40, 48)}
    offers = [
        {
            "paper": paper,
            "capacity": rng.randint(170, 230),
            "queue_hours": queue,
            "shipping_hours": delivery,
            "unit_cents": unit,
            "setup_cents": setup,
        }
        for queue, delivery, unit, setup in (
            (rng.randint(1, 3), rng.randint(1, 3), 17, rng.randint(100, 130)),
            (rng.randint(5, 9), rng.randint(5, 9), 10, rng.randint(0, 25)),
            (rng.randint(2, 5), rng.randint(5, 9), 3, rng.randint(380, 455)),
            (1, 1, 2, 0),
        )
    ]
    if rng.getrandbits(1):
        offers[-1]["paper"] = "gloss" if paper == "matte" else "matte"
    else:
        offers[-1]["capacity"] = job["copies"] - 1
    return job, offers


def supply(service, rng, ids, previous):
    """Providers keep their names across inventory changes. Their terms can change."""
    job, offers = {"parcel": _parcel, "desk": _desk, "press": _press}[service](rng)
    roles = rng.sample(ids, len(ids))
    if previous is not None:
        # A refreshed inventory changes every provider's role.
        while any(row["id"] == key for row, key in zip(previous, roles, strict=True)):
            rng.shuffle(roles)
    return job, [dict(row, id=key) for row, key in zip(offers, roles, strict=True)]


@dataclass
class Plan:
    """A failed direct write has different consequences in each service."""

    current: str | None
    carried: int = 0

    def requirements(self, service, order):
        if service == "press":
            return {**order, "copies": order["copies"] + self.carried}
        return order.copy()

    def fulfill(self, service, write, feasible, job):
        if write is not None:
            if service == "desk":
                self.current = None
            if service == "press" or write in feasible:
                self.current = write
        fit = self.current in feasible
        if service == "press":
            self.carried = 0 if fit else min(job["copies"], 120)
        return fit
