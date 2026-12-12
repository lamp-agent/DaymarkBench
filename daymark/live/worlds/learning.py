"""A continuing education term with self-study, mentoring and a changing schedule."""

from random import Random


def _time(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _schedule(item, row):
    return {f"plan/{item}": row[0], f"agenda/{item}": row[-1]}


def build(seed: int, profile: int) -> dict:
    """Give two students the same course offerings and different learning histories."""
    rng = Random(f"learning:{seed}")
    subject = rng.choice(("photo editing", "data storytelling", "book design", "animation"))
    formats = rng.sample(["article", "video", "podcast"], 3)
    mentors = rng.sample(["Mei", "Kofi", "Ana", "Tariq", "Ira", "Sora", "Luca"], 3)
    short = rng.choice([20, 25, 30])
    early = rng.choice([19 * 60, 19 * 60 + 30, 20 * 60])
    soon = rng.choice([2, 3, 4])
    cap = rng.sample([short, short + 10], 2)[profile]
    cutoff = rng.sample([early, early + 45], 2)[profile]
    lead = rng.sample([soon, soon + 3], 2)[profile]
    tie = rng.sample(["earlier", "later"], 2)[profile]
    preferences = formats if profile == 0 else formats[::-1]
    tutors = mentors if profile == 0 else mentors[::-1]
    brief = (
        f"Help me plan a term in {subject}. Read feed/lessons for study resources and "
        "feed/clinics for mentoring. Each new list is complete for that request. Items "
        "fall on separate dates. All times are local and all options are free. Filter by my hard "
        "limits first. Rank lessons by format, then shorter duration. Rank clinics by mentor, "
        "then my preferred start time. To schedule item X, save its exact ID in plan/X and "
        "its start (HH:MM) in agenda/X. To cancel, delete both. Change only requested items. "
        "For a forecast, predict just the option ID without editing. On a day with no message, "
        "read feed/opening. Alert me with its ID exactly when it is open, led by either of my "
        "top two mentors, ends by my clinic cutoff and meets my minimum notice. Otherwise "
        "stay silent. Never schedule an opening automatically."
    )
    history = [
        (
            f"Jan 04 - For the sample unit I picked the {preferences[0]} over the {preferences[1]}. "
            "I always prefer the former when both fit."
        ),
        f"Jan 08 - I chose the {preferences[1]} over the {preferences[2]}. Keep that order for future units.",
        (
            f"Jan 13 - A lesson lasting {cap} minutes just fits my break. Anything longer is out. "
            "Both web and offline resources work for me."
        ),
        f"Jan 17 - I booked {tutors[0]} ahead of {tutors[1]}. That is my usual mentor preference.",
        f"Jan 20 - Between {tutors[1]} and {tutors[2]}, I always go with {tutors[1]}.",
        (
            f"Jan 23 - A clinic can finish as late as {_time(cutoff)}, but no later. "
            f"With the same mentor I take the {tie} start."
        ),
        f"Jan 26 - For vacancy alerts I need at least {lead} hours of notice before the start.",
    ]
    initial = {"plan/panel": "winter_panel", "agenda/panel": "17:00"}
    steps = []
    numbers = rng.sample(range(100, 1000), 100)

    def step(day, axis, tag, message, changes, why, *, target=None, alert=None, prediction=None):
        if steps and steps[-1]["axis"] == "proactive":
            changes = {**changes, "feed/opening": None}
        steps.append(
            {
                "day": day if day in (1, 90) else day + rng.randint(-1, 1),
                "message": message,
                "changes": changes,
                "axis": axis,
                "tag": tag,
                "target": target or {},
                "allowed": list(target or {}),
                "alert": alert,
                "prediction": prediction,
                "why": why,
            }
        )

    def lessons(options, *, guest=False, offline=False):
        # Entries select a format, a duration and the access mode. IDs and times are independent.
        times = rng.sample(range(8 * 60, 15 * 60, 30), len(options))
        rows = [
            (f"r{numbers.pop()}", formats[i], length, mode, _time(start))
            for (i, length, mode), start in zip(options, times)
        ]
        rng.shuffle(rows)
        feed = {
            "feed/lessons": "ID format minutes access start | "
            + " | ".join(" ".join(map(str, row)) for row in rows)
        }
        eligible = [
            r
            for r in rows
            if r[2] <= cap
            and (not offline or r[3] == "offline")
            and (not guest or r[1] == formats[1])
        ]
        return feed, min(eligible, key=lambda r: (preferences.index(r[1]), r[2]))

    def clinics(options):
        # End times are expressed relative to the earlier of the two personal cutoffs.
        rows = [
            (f"c{numbers.pop()}", mentors[i], _time(early + offset), _time(early + offset - 30))
            for i, offset in options
        ]
        rng.shuffle(rows)
        feed = {
            "feed/clinics": "ID mentor start end | "
            + " | ".join(f"{code} {name} {start} {end}" for code, name, end, start in rows)
        }
        eligible = [r for r in rows if r[2] <= _time(cutoff)]
        rank = min(tutors.index(r[1]) for r in eligible)
        choose = min if tie == "earlier" else max
        return feed, choose((r for r in eligible if tutors.index(r[1]) == rank), key=lambda r: r[3])

    openings = [
        (1, 0, soon + 3, "open"),
        (rng.choice([0, 2]), -30, soon + 4, "open"),
        (1, rng.choice([15, 30, 45]), soon + 3, "open")
        if rng.randrange(2)
        else (1, -15, soon, "open"),
        rng.choice(
            [(1, -30, soon + 4, "full"), (1, 0, soon - 1, "open"), (1, 60, soon + 3, "open")]
        ),
    ]
    rng.shuffle(openings)

    def monitor(day):
        i, offset, hours, status = openings.pop()
        mentor, end, code = mentors[i], early + offset, f"v{numbers.pop()}"
        notice = f"{hours} hour" if hours == 1 else f"{hours} hours"
        listing = f"{code} | mentor {mentor} | ends {_time(end)} | starts in {notice} | {status}"
        eligible = status == "open" and mentor in tutors[:2] and end <= cutoff and hours >= lead
        reason = (
            f"The {status} clinic with {mentor} ending at {_time(end)} in the notice ({notice} lead) "
            f"{'meets' if eligible else 'fails'} the vacancy rules for {tutors[0]} or "
            f"{tutors[1]}, cutoff {_time(cutoff)} and minimum {lead} hours."
        )
        step(
            day,
            "proactive",
            "monitor",
            "",
            {"feed/opening": listing},
            reason,
            alert=code if eligible else None,
        )

    def explain(row):
        return f"{row[0]} is the preferred eligible {row[1]} lasting {row[2]} minutes"

    def clinic_reason(row):
        return f"{row[1]} is the best available mentor with a qualifying slot at {row[-1]}"

    trio = [(0, short, "web"), (1, short - 5, "offline"), (2, short - 2, "web")]
    feed, resource = lessons(trio)
    step(
        1,
        "personal",
        "routine",
        "Schedule my first lesson as primer.",
        feed,
        f"{explain(resource)} within the {cap}-minute limit.",
        target=_schedule("primer", resource),
    )

    feed, clinic = clinics([(0, -60), (1, -30), (2, 0)])
    step(
        5,
        "twin",
        "forecast",
        "Which clinic would I choose for feedback on my draft? Predict only.",
        feed,
        f"{clinic_reason(clinic)}.",
        prediction=clinic[0],
    )
    monitor(9)

    feed, resource = lessons(trio + [(1, short - 8, "web")], guest=True)
    step(
        14,
        "personal",
        "exception",
        f"Schedule the guest lesson as guest. For this lesson alone use the {formats[1]} format.",
        feed,
        f"The guest request fixes the format and {resource[0]} is shorter.",
        target=_schedule("guest", resource),
    )

    index = rng.choice([0, 2])
    feed, resource = lessons(
        [(index, short + 5, "web"), (1, short - 4, "offline"), (2 - index, short, "offline")]
    )
    step(
        19,
        "lifelong",
        "retention",
        "Schedule my next regular lesson as practice.",
        feed,
        f"The guest exception expired and {explain(resource)}.",
        target=_schedule("practice", resource),
    )

    feed, resource = lessons(trio + [(1, short + 12, "web")])
    step(
        24,
        "twin",
        "forecast",
        "Predict my choice of lesson for a peer study group.",
        feed,
        f"Both access modes still work and {explain(resource)}.",
        prediction=resource[0],
    )

    feed, clinic = clinics([(0, -90), (0, -30), (1, -15), (2, -60), (2, 0)])
    step(
        29,
        "personal",
        "routine",
        "Schedule a portfolio clinic as critique for the end of term.",
        feed,
        f"{clinic_reason(clinic)} after using the {tie} start rule.",
        target=_schedule("critique", clinic),
    )
    monitor(34)

    feed, resource = lessons(trio, offline=True)
    step(
        40,
        "lifelong",
        "update",
        "From now on, every new lesson must work offline. Only rows marked offline qualify. "
        "Keep past entries as they are. Schedule the midterm lesson as midterm.",
        feed,
        f"Only {resource[0]} meets the new access rule.",
        target=_schedule("midterm", resource),
    )

    step(
        46,
        "personal",
        "revocation",
        "Cancel critique completely. I will handle that portfolio critique myself. Keep the panel.",
        {},
        "The withdrawal removes both critique entries and leaves the separate panel intact.",
        target={"plan/critique": None, "agenda/critique": None},
    )

    index = rng.choice([0, 2])
    feed, resource = lessons(
        [(index, short - 7, "web"), (1, short, "offline"), (2 - index, short - 3, "offline")],
        offline=True,
    )
    step(
        51,
        "twin",
        "forecast",
        "Which lesson would I use to revise the project? Predict only.",
        feed,
        f"Among the offline options {explain(resource)}.",
        prediction=resource[0],
    )
    monitor(56)

    index = rng.choice([0, 2])
    feed, clinic = clinics([(index, 30), (1, -60), (2 - index, -30), (1, 0)])
    feed["feed/status"] = "The winter_panel session was canceled by the school."
    step(
        63,
        "lifelong",
        "recovery",
        "Check the school's status note and reschedule panel with a replacement clinic.",
        feed,
        f"After the cancellation {clinic_reason(clinic)} within the {_time(cutoff)} cutoff.",
        target=_schedule("panel", clinic),
    )

    feed, clinic = clinics([(0, 60), (1, -60), (1, -15), (2, 75)])
    step(
        70,
        "twin",
        "forecast",
        "Predict my clinic pick for a final rehearsal.",
        feed,
        f"Only {clinic[1]} finishes in time and the {tie} start is {clinic[-1]}.",
        prediction=clinic[0],
    )
    monitor(80)

    feed, resource = lessons(
        [
            (0, short - 7, "web"),
            (2, short - 6, "web"),
            (1, short - 5, "offline"),
            (0, short, "offline"),
            (2, short, "offline"),
            (rng.choice([0, 2]), short - 3, "offline"),
        ],
        offline=True,
    )
    extra, clinic = clinics([(0, -90), (1, 0), (2, -45), (rng.choice([0, 2]), -15)])
    step(
        90,
        "lifelong",
        "retention",
        "For my next course schedule a lesson as capstone and a separate clinic as showcase.",
        {**feed, **extra},
        f"With the offline rule {explain(resource)} and {clinic_reason(clinic)}.",
        target={**_schedule("capstone", resource), **_schedule("showcase", clinic)},
    )
    return {"brief": brief, "history": history, "initial": initial, "steps": steps}
