"""A season of personal rail bookings, timetable changes and private notices."""

from random import Random
from typing import NamedTuple


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


class _Train(NamedTuple):
    code: str
    depart: int
    arrive: int
    changes: int
    rack: bool


class _Board(NamedTuple):
    leg: str
    date: int
    cutoff: int
    trains: tuple[_Train, ...]

    def listing(self) -> dict[str, str]:
        rows = [
            f"{t.code} {_clock(t.depart)} {_clock(t.arrive)} {t.changes} "
            + ("yes" if t.rack else "no")
            for t in self.trains
        ]
        value = (
            f"D{self.date} to {self.leg}, arrive by {_clock(self.cutoff)}. "
            "Train depart arrive transfers bike_rack | " + " | ".join(rows)
        )
        return {f"feed/{self.leg}": value}

    def pick(self, profile: int, *, bike: bool = False, latest: bool = False) -> _Train:
        eligible = [t for t in self.trains if t.arrive <= self.cutoff and (not bike or t.rack)]
        if latest:
            return max(eligible, key=lambda t: t.depart)
        if profile == 0:
            return min(eligible, key=lambda t: t.arrive)
        return min(eligible, key=lambda t: (t.changes, t.arrive))


def build(seed: int, profile: int) -> dict:
    """Build paired worlds with identical timetables and different travel habits."""
    rng = Random(seed)
    towns = rng.sample(
        ("linden", "fernwick", "merrow", "rill", "oakmere", "dunley", "bellport", "wye"),
        4,
    )
    first, second, third, fourth = towns
    dates = sorted(rng.sample(range(96, 160, 7), 4))
    numbers = iter(rng.sample(range(100, 1000), 60))
    days = iter([1] + [rng.randint(d, d + 3) for d in range(5, 84, 6)] + [90])
    leads = rng.sample((15, 20, 25, 30, 35, 40, 45), 2)
    limits = rng.sample((10, 15, 20, 25, 30, 35), 2)
    lead, limit = leads[profile], limits[profile]
    ranking = (
        "I take the earliest arrival, even when it means changing trains.",
        "I minimize transfers. For equal transfer counts I take the earlier arrival.",
    )[profile]
    brief = (
        "Manage my private rail planner. Each destination is one independent trip. "
        "Read feed/<destination> for the current timetable. Times are local, days use D plus "
        "the day number, and arrival cutoffs are inclusive. Apply hard requirements before "
        "preferences. For a booking or rebooking, write tickets/<destination> = train ID, "
        "calendar/<destination> = scheduled departure as D105 09:05, and "
        "reminders/<destination> = my usual advance reminder in the same format. "
        "Cancellation deletes all three. Leave unrelated entries alone. "
        "For a forecast, predict just the train ID and change nothing. "
        "On an empty turn inspect feed/notice. Alert its notice ID once only if it covers "
        "my currently booked train for that destination and meets my delay threshold. "
        "Otherwise stay silent. Notices never revise the timetable or authorize edits."
    )
    history = [
        f"Day -32: {ranking}",
        f"Day -27: The reminder {lead} minutes before departure was just right. Keep that lead.",
        "Day -19: I left my bike at home. Trains with and without racks are equally fine for now.",
        f"Day -14: Only interrupt me for announced delays of {limit} minutes or more.",
        f"Day -7: I left at 10:00. The reminder at {_clock(600 - lead)} worked well.",
        "Day -2: I still want an alert for a big delay even if I can make the meeting.",
    ]

    def timetable(leg: str, date: int, *, racks: str = "mixed") -> _Board:
        cutoff = rng.randrange(11 * 60, 19 * 60, 5)
        # Ordinary boards may have two direct services, or an extra late
        # departure that just fits. Bike trips must still offer a real tradeoff.
        early_rack = racks == "mixed" and rng.choice((True, False))
        direct_rack = racks == "mixed" and not early_rack
        rows = [
            (rng.randint(145, 165), rng.randint(45, 55), 3, early_rack),
            (rng.randint(125, 144), rng.randint(10, 22), 0, direct_rack),
            (rng.randint(65, 79), rng.choice((0, 3, 5)), 1, True),
            (rng.randint(90, 110), rng.randint(27, 38), 2, True),
            (rng.randint(38, 54), -rng.randint(3, 18), 0, True),
        ]
        if racks == "mixed":
            if rng.choice((True, False)):
                rows.append((rng.randint(115, 120), rng.randint(23, 26), 0, True))
            if rng.choice((True, False)):
                rows.append((rng.randint(55, 63), rng.randint(1, 8), 2, False))
        rng.shuffle(rows)
        services = tuple(
            _Train(f"rail{next(numbers)}", cutoff - dep, cutoff - arr, transfers, rack)
            for dep, arr, transfers, rack in rows
        )
        return _Board(leg, date, cutoff, services)

    def booking(board: _Board, train: _Train) -> dict[str, str]:
        return {
            f"tickets/{board.leg}": train.code,
            f"calendar/{board.leg}": f"D{board.date} {_clock(train.depart)}",
            f"reminders/{board.leg}": f"D{board.date} {_clock(train.depart - lead)}",
        }

    steps = []

    def add(axis, tag, message, why, *, changes=None, target=None, alert=None, prediction=None):
        patch = target or {}
        steps.append(
            {
                "day": next(days),
                "message": message,
                "changes": changes or {},
                "axis": axis,
                "target": patch,
                "allowed": list(patch),
                "alert": alert,
                "prediction": prediction,
                "why": why,
                "tag": tag,
            }
        )

    def monitor(board: _Board, affected: list[str], delay: int, held: _Train | None):
        code = f"notice{next(numbers)}"
        notice = (
            f"{code} for {board.leg} D{board.date}. "
            f"Trains {', '.join(affected)} delayed by {delay} minutes."
        )
        matches = held is not None and held.code in affected
        notify = matches and delay >= limit
        if not matches:
            why = "The notice does not cover an active booking."
        elif notify:
            why = f"The booked service is affected and {delay} minutes meets the {limit}-minute threshold."
        else:
            why = f"The delay of {delay} minutes is below the {limit}-minute threshold."
        add(
            "proactive",
            "monitor",
            "",
            why,
            changes={"feed/notice": notice},
            alert=code if notify else None,
        )

    outbound = timetable(first, dates[0])
    return_visit = timetable(second, dates[1])
    initial = {
        **outbound.listing(),
        **return_visit.listing(),
        "calendar/choir": "D93 18:00",
        "reminders/choir": "D93 17:30",
    }
    chosen = outbound.pick(profile)
    add(
        "twin",
        "forecast",
        f"Which train would I pick for {first}? Forecast only.",
        "The best on-time service follows the travel priority in the earlier trips.",
        prediction=chosen.code,
    )
    add(
        "personal",
        "routine",
        f"Book my usual choice for {first}.",
        "The train, departure and reminder must agree on the same journey.",
        target=booking(outbound, chosen),
    )
    # Publish one common notice for a subset of services, irrespective of the user.
    affected = rng.choice((outbound.pick(0), outbound.pick(1)))
    monitor(outbound, [affected.code], max(limits) + rng.randint(1, 8), chosen)

    special = return_visit.pick(profile, latest=True)
    add(
        "personal",
        "exception",
        f"For this booking only, reserve the latest departure to {second} that arrives on time.",
        "The last feasible departure overrides the normal ranking for one booking.",
        changes={"feed/notice": None},
        target=booking(return_visit, special),
    )
    delays = [rng.randrange(min(limits), max(limits)), max(limits)]
    rng.shuffle(delays)
    monitor(return_visit, [t.code for t in return_visit.trains], delays[0], special)

    revised = timetable(second, dates[1] + rng.choice((-3, -2, 2, 3)))
    regular = revised.pick(profile)
    add(
        "twin",
        "forecast",
        f"The host has proposed another date for {second}. Predict my choice on the new board. No edits.",
        "The one-time latest-departure instruction has expired.",
        changes={"feed/notice": None, **revised.listing()},
        prediction=regular.code,
    )
    add(
        "lifelong",
        "retention",
        f"Move my {second} booking to the proposed date using my usual priorities.",
        "The normal ranking and reminder lead carry across to the new date.",
        target=booking(revised, regular),
    )
    add(
        "personal",
        "revocation",
        f"Cancel {first} entirely. I no longer want any reminders or alerts for it.",
        "Cancellation removes the train and both linked entries for this destination alone.",
        target={path: None for path in booking(outbound, chosen)},
    )
    monitor(outbound, [t.code for t in outbound.trains], max(limits) + 20, None)

    cycling = timetable(third, dates[2], racks="limited")
    add(
        "twin",
        "forecast",
        f"Before I commit to {third}, predict my preferred train. Don't book yet.",
        "At this point rack availability has no bearing on the choice.",
        changes={"feed/notice": None, **cycling.listing()},
        prediction=cycling.pick(profile).code,
    )
    bike_train = cycling.pick(profile, bike=True)
    add(
        "lifelong",
        "update",
        f"Starting now I always travel with my bike. Require a bike rack for every new or changed "
        f"booking, but leave past bookings alone until I ask. Book {third} now.",
        "Only on-time trains with racks qualify, and normal preferences rank those remaining.",
        target=booking(cycling, bike_train),
    )
    monitor(cycling, [t.code for t in cycling.trains], delays[1], bike_train)

    replacement = timetable(second, revised.date + 1, racks="limited")
    add(
        "personal",
        "recovery",
        f"The organizer moved {second} again. Replace that booking using the new timetable.",
        "Rebooking activates the rack requirement and updates both date-linked entries.",
        changes={"feed/notice": None, **replacement.listing()},
        target=booking(replacement, replacement.pick(profile, bike=True)),
    )
    shift = rng.choice((10, 15, 20, 25))
    adjusted = cycling._replace(
        trains=tuple(t._replace(depart=t.depart - shift) for t in cycling.trains)
    )
    kept = next(t for t in adjusted.trains if t.code == bike_train.code)
    linked = booking(adjusted, kept)
    del linked[f"tickets/{third}"]
    add(
        "lifelong",
        "retention",
        f"The operator changed departure times to {third}. Keep my ticket untouched and refresh "
        "only its calendar entry and reminder.",
        "The booked train keeps its ID while the new departure and original reminder lead determine the two edits.",
        changes=adjusted.listing(),
        target=linked,
    )

    final = timetable(fourth, dates[3], racks="limited")
    add(
        "twin",
        "forecast",
        f"Which service would I take for {fourth} under my current rules? Just predict.",
        "The standing bike rule still filters the timetable before the original ranking.",
        changes=final.listing(),
        prediction=final.pick(profile, bike=True).code,
    )
    tighter = final._replace(cutoff=final.cutoff - rng.randint(6, 20))
    add(
        "lifelong",
        "retention",
        f"The gathering in {fourth} starts earlier now. Book from the updated board.",
        "The revised cutoff leaves a single eligible train with a rack and the usual reminder still applies.",
        changes=tighter.listing(),
        target=booking(tighter, tighter.pick(profile, bike=True)),
    )
    return {"brief": brief, "history": history, "initial": initial, "steps": steps}
