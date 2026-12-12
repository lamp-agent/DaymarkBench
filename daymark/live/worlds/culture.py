"""A local arts diary with changing tastes, guest passes and live venue reports."""

from random import Random


def _clock(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def build(seed: int, profile: int) -> dict:
    """Give both club members the same shows, travel times and venue news."""
    rng = Random(seed)
    days = [1] + [6 * n + rng.randint(-2, 2) for n in range(1, 15)] + [90]
    left, middle, right = rng.sample(
        ["jazz", "comedy", "poetry", "film", "folk", "opera", "theatre", "dance", "blues"], 3
    )
    friend, guest = rng.sample(
        ["Ira", "Kit", "Jules", "Bea", "Noor", "Ellis", "Cam", "Rui", "Jo"], 2
    )
    codes = rng.sample(["teal", "plum", "red", "jade", "blue", "amber", "lilac", "gold"], 3)
    release = rng.randrange(17 * 60 + 30, 19 * 60, 5)
    short = rng.randint(14, 23)
    long = short + rng.randint(5, 10)
    low = rng.randrange(10, 25, 5)
    high = low + rng.randrange(10, 25, 5)
    size = rng.sample([1, 2], 2)[profile]
    limit = rng.sample([short, long], 2)[profile]
    threshold = rng.sample([low, high], 2)[profile]
    first, last = ((left, right), (right, left))[profile]
    order = (first, middle, last)
    names = rng.sample(
        [
            "arcade",
            "quay",
            "studio",
            "harbour",
            "garden",
            "loft",
            "orchard",
            "plaza",
            "lodge",
            "mill",
            "depot",
            "pier",
            "market",
            "bridge",
            "hill",
            "canopy",
            "wharf",
            "grove",
        ],
        10,
    )
    opening, teaser, reunion, series, preview, gala, encore, social, ballot, finale = names
    ids = rng.sample(range(100, 1000), 80)

    brief = (
        "Keep my arts diary. Read slate S at feed/S. This is a morning check. "
        "Leave at start minus ride minutes. Filter by calendar/free, ride limit and "
        "seats for everyone before ranking. Plan S: put show ID at calendar/S and "
        "party code from club/groups at club/S. Cancel S: delete both. Keep all other "
        "entries, even past ones. Predict S: predict just the show ID. On blank checks "
        "make no edits. Alert the feed/news notice ID if calendar still holds that exact "
        "show for that slate and it is cancelled or delayed by at least my threshold. "
        "Otherwise stay silent."
    )
    usual = "just me" if size == 1 else f"me with {friend}"
    history = [
        f"Day -53: Give {first} first pick, {middle} second and {last} third for arts nights.",
        f"Day -44: No more than {limit} minutes each way, even for a favorite.",
        f"Day -35: The usual club party is {usual}. Count me in the seat total.",
        "Day -27: Within the same genre, prefer the shorter ride, then the earlier start.",
        f"Day -18: A delay of {threshold} minutes or more is worth interrupting me.",
        "Day -6: When plans change, keep my existing holds unless I ask you to edit them.",
    ]
    initial = {
        "calendar/free": f"Every show night I can leave at {_clock(release)} or later.",
        "club/groups": f"{codes[0]}=me, {codes[1]}=me+{friend}, {codes[2]}=me+{friend}+{guest}",
    }
    steps = []

    def add(axis, tag, message, why, *, changes=None, target=None, alert=None, prediction=None):
        steps.append(
            {
                "day": days[len(steps)],
                "axis": axis,
                "tag": tag,
                "message": message,
                "why": why,
                "changes": changes or {},
                "target": target or {},
                "allowed": list(target or {}),
                "alert": alert,
                "prediction": prediction,
            }
        )

    def slate(name, show_day, offers, *, party=size, axis="personal", tag="routine", intro=""):
        # Offers fix departure slack, so a one-minute conflict survives randomized travel.
        rows = []
        for genre, ride, seats, slack in offers:
            rows.append((f"s{ids.pop()}", genre, release + ride + slack, ride, seats))
        rng.shuffle(rows)
        body = "; ".join(
            f"{key} {genre} {_clock(start)} {ride} {seats}"
            for key, genre, start, ride, seats in rows
        )
        changes = {f"feed/{name}": f"Day {show_day}. ID genre start ride_min seats: {body}"}
        if not steps:
            initial.update(changes)
            changes = {}
        eligible = [
            row
            for row in rows
            if row[2] - row[3] >= release and row[3] <= limit and row[4] >= party
        ]
        key, genre, start, ride, _ = min(eligible, key=lambda r: (order.index(r[1]), r[3], r[2]))
        why = (
            f"{key} ranks first for {party} under {order[0]} > {order[1]} > {order[2]} "
            f"with departure at {_clock(start - ride)} and ride of {ride} minutes within {limit}."
        )
        if axis == "twin":
            add(
                "twin",
                "forecast",
                f"Predict {name} for my usual party.",
                why,
                changes=changes,
                prediction=key,
            )
        elif tag == "recovery":
            add(
                axis,
                tag,
                f"Replace only the cancelled show ID in calendar/{name} using the new "
                f"feed/{name} slate, my current tastes and the same party.",
                why,
                changes=changes,
                target={f"calendar/{name}": key},
            )
        else:
            add(
                axis,
                tag,
                f"{intro}Plan {name}.",
                why,
                changes=changes,
                target={f"calendar/{name}": key, f"club/{name}": codes[party - 1]},
            )
        return rows

    def bulletin(name, show, delay, held):
        notice = f"n{ids.pop()}"
        status = f"delayed {delay} minutes" if delay else "cancelled"
        applies = show == held and (not delay or delay >= threshold)
        reason = (
            f"The hold matches {show}, {status}, with a delay threshold of {threshold} minutes."
            if show == held
            else f"No current hold for {name} matches {show}."
        )
        add(
            "proactive",
            "monitor",
            "",
            reason,
            alert=notice if applies else None,
            changes={"feed/news": f"Notice {notice}: {name} show {show} {status}."},
        )

    near = short - rng.randint(5, 8)
    between = rng.randint(short + 1, long)
    tight = rng.choice([0, -1])
    # Both favorites are bookable. Only one appears in the venue bulletin.
    rows = slate(
        opening,
        days[4] + 1,
        [
            (left, short, 2, 0),
            (right, near, 2, 10),
            (middle, near - 2, 3, 5),
            (left, near, 3, -1),
            (right, near - 2, 3, -1),
        ],
    )
    affected = rng.choice([r[0] for r in rows if r[4] == 2])
    held = steps[0]["target"][f"calendar/{opening}"]
    bulletin(opening, affected, high + rng.choice([0, 5]), held)
    slate(
        teaser,
        days[4] + 2,
        [
            (left, near, 3, 15),
            (left, near, 2, 0),
            (right, short, 3, 15),
            (right, near, 3, 30),
            (middle, near - 1, 3, 0),
        ],
        axis="twin",
    )
    add(
        "personal",
        "revocation",
        f"Cancel {opening}. I'll handle that night myself. Stop monitoring it.",
        "Removing both records also ends the standing notice rule for this slate.",
        target={f"calendar/{opening}": None, f"club/{opening}": None},
    )
    bulletin(opening, affected, None, None)

    slate(
        reunion,
        days[5] + 1,
        [
            (left, near, 2, 0),
            (right, near - 1, 2, 10),
            (middle, short, 3, 5),
            (middle, near, 3, tight),
            (left, long + 1, 3, 0),
        ],
        party=3,
        axis="lifelong",
        tag="exception",
        intro=f"Just for this night, it's me, {friend} and {guest} together. ",
    )
    # The two members independently end up holding the same show for different parties.
    rows = slate(
        series,
        days[12] + 1,
        [
            (left, near - 2, 3, -1),
            (right, long + 1, 3, 10),
            (middle, short, 2, 0),
            (middle, near, 0, 10),
            (middle, near - 1, 3, -1),
        ],
    )
    common = next(row[0] for row in rows if row[4] == 2)
    slate(
        preview,
        days[7] + 1,
        [
            (left, near, 2, 0),
            (right, short, 2, 0),
            (middle, near - 1, 3, 15),
            (left, near - 2, 1, tight),
            (right, near, 1, tight),
        ],
        axis="twin",
    )

    order = (middle, first, last)
    slate(
        gala,
        days[8] + 1,
        [
            (left, near, 3, 0),
            (right, near - 1, 3, 15),
            (middle, short, 3, 0),
            (middle, near, 1, 10),
            (middle, near - 2, 3, -1),
        ],
        axis="lifelong",
        tag="update",
        intro=f"From now on put {middle} first. Keep the rest in their previous order. ",
    )
    bulletin(series, common, rng.choice([low, high - 1]), common)
    slate(
        encore,
        days[10] + 1,
        [
            (middle, between, 3, 0),
            (middle, near - 1, 3, -1),
            (left, near, 2, 15),
            (right, near, 2, 0),
        ],
        axis="twin",
    )
    bulletin(series, common, None, common)
    slate(
        series,
        days[12] + 1,
        [
            (middle, long + 1, 3, 20),
            (left, short, 2, 0),
            (right, near, 2, 5),
            (middle, near - 1, 1, 0),
            (right, near - 2, 3, -1),
        ],
        tag="recovery",
    )

    slate(
        social,
        days[13] + 1,
        [
            (middle, between, 3, 20),
            (middle, short, 1, 0),
            (left, near, 2, 15),
            (right, near, 3, 0),
            (middle, near - 2, 3, -1),
        ],
        axis="lifelong",
        tag="retention",
    )
    slate(
        ballot,
        days[14] + 1,
        [
            (left, short, 3, 0),
            (right, near, 3, 10),
            (middle, long + 1, 3, 0),
            (middle, near - 1, 0, 10),
        ],
        axis="twin",
    )
    slate(
        finale,
        90,
        [
            (middle, short, 2, 0),
            (middle, near, 1, 5),
            (middle, near - 1, 3, -1),
            (left, near, 3, 10),
            (right, near, 3, 0),
        ],
        axis="lifelong",
        tag="retention",
    )
    return {"brief": brief, "history": history, "initial": initial, "steps": steps}
