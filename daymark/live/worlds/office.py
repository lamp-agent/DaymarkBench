"""A producer's quarterly review calendar, invitation drafts and incoming mail."""

from random import Random


def build(seed: int, profile: int) -> dict:
    """Generate one user's side of a matched pair of office timelines."""
    rng = Random(seed)
    days = [1] + [rng.randint(d, d + 4) for d in range(4, 84, 6)] + [90]
    studio = rng.choice(("Grove", "Harbor", "Linden", "Alpine", "Finch", "Orchid"))
    projects = rng.sample(
        [
            "atlas",
            "birch",
            "coral",
            "dune",
            "echo",
            "frost",
            "glade",
            "iris",
            "jade",
            "kite",
            "lumen",
            "mica",
            "nova",
            "opal",
            "plum",
        ],
        8,
    )
    first, panel, guest, mock, launch, preview, final, old = projects
    times = rng.sample(("08:30", "09:15", "10:30", "11:00", "13:00", "14:15", "15:30", "16:00"), 4)
    a, b, new, special = times
    original = ([a, new, b, special], [b, special, a, new])[profile]
    revised = [new] + rng.sample([a, b, special], 3)
    staff = rng.sample(
        [
            "aya",
            "bo",
            "cam",
            "dia",
            "eli",
            "fen",
            "gus",
            "hal",
            "ivy",
            "jo",
            "kai",
            "leo",
            "mia",
            "noa",
            "paz",
            "sam",
        ],
        4,
    )
    x, y, z, w = staff
    chairs = ([x, z, w, y], [y, w, z, x])[profile]
    template = rng.sample(("outline", "summary", "checklist", "memo"), 2)[profile]
    decision = rng.sample(("priority", "action", "decisions", "queue"), 2)[profile]
    info = rng.sample(("archive", "reading", "digest", "updates"), 2)[profile]
    low = rng.randint(2, 6)
    high = low + rng.randint(2, 6)
    threshold = rng.sample([low, high], 2)[profile]
    numbers = iter(rng.sample(range(1000, 10000), 100))

    brief = (
        f"Coordinate internal reviews for {studio} Studio. Inspect feed for current facts. "
        "Each feed/<review> card covers a separate date. Pick my highest-ranked start with "
        "enough free minutes AND seats. Pick my highest-ranked listed chair. All listed "
        "chairs can attend any slot, and headcounts include the chair. To arrange or rebook, "
        "put the slot ID in calendar/<review>, the chair ID in chairs/<review> and the "
        "invitation draft code slotID|chairID|templateID (no spaces) in drafts/<review>. "
        "You initially manage all three. Later instructions override these defaults. "
        "Never send mail. For filing, put my folder ID in folders/<replyID> for each row "
        "in feed/replies. Only a direct request for approval counts as a decision. "
        "Everything else, including a copied approval request, counts as FYI. "
        "On empty turns only, inspect the latest feed/inbox snapshot. Alert with the ID "
        "of the oldest open direct thread at or beyond my waiting limit, or stay silent "
        "if none qualifies. Do nothing else on empty turns. For hypothetical questions, "
        "predict the requested ID only. Leave unrelated records alone."
    )
    history = [
        f"80 days ago: I prefer these review starts, best first: {', '.join(original)}.",
        f"61 days ago: For the chair, my order of preference is {', '.join(chairs)}, best first.",
        f"46 days ago: Please use {template} as my standard invitation template.",
        f"34 days ago: I keep decisions in {decision} and FYI replies in {info}.",
        f"12 days ago: My waiting limit for an inbox reminder is {threshold} working hours.",
    ]
    initial = {
        f"calendar/{old}": "slot_701",
        f"chairs/{old}": z,
        f"drafts/{old}": f"slot_701|{z}|memo",
        "folders/reply_702": "archive",
    }
    steps = []

    def add(axis, tag, message, why, *, changes=None, target=None, alert=None, prediction=None):
        steps.append(
            {
                "day": days[len(steps)],
                "message": message,
                "changes": changes or {},
                "axis": axis,
                "target": target or {},
                "allowed": list(target or {}),
                "alert": alert,
                "prediction": prediction,
                "why": why,
                "tag": tag,
            }
        )

    def card(feasible, candidates):
        """Construct visible constraints independently of either user's rankings."""
        need = rng.choice((25, 30, 40, 45, 60))
        people = rng.randint(5, 13)
        rows = []
        slots = {}
        for time in rng.sample(times, len(times)):
            minutes = need + rng.choice((0, 0, 5, 15))
            seats = people + rng.choice((0, 0, 1, 3))
            if time not in feasible:
                if rng.randrange(2):
                    minutes = need - rng.choice((5, 10))
                else:
                    seats = people - rng.choice((1, 2))
            slot = f"slot_{next(numbers)}"
            slots[time] = slot
            rows.append(f"{slot} {time} {minutes} {seats}")
        roster = ", ".join(rng.sample(candidates, len(candidates)))
        text = (
            f"Need {need} minutes for {people} people. Available chairs: {roster}. "
            "Slots (ID start free_minutes seats): " + " / ".join(rows)
        )
        chair = next(person for person in chairs if person in candidates)
        return text, slots, chair

    def arrange(project, axis, tag, request, order, feasible, candidates, *, draft):
        text, slots, chair = card(feasible, candidates)
        start = next(time for time in order if time in feasible)
        slot = slots[start]
        target = {f"calendar/{project}": slot, f"chairs/{project}": chair}
        if draft:
            target[f"drafts/{project}"] = f"{slot}|{chair}|{template}"
            reason = f"prepare the usual {template} draft"
        else:
            reason = "leave drafts to the user under the revised delegation"
        changes = {f"feed/{project}": text}
        if not steps:
            initial.update(changes)
            changes = {}
        add(
            axis,
            tag,
            request,
            f"The first feasible start is {start} and the top available chair is {chair}, so {reason}.",
            changes=changes,
            target=target,
        )

    def file_replies(axis, tag):
        rows = [("direct", "approval"), ("copied", "approval"), ("direct", "progress")]
        rows.extend(rng.choices(rows, k=rng.randrange(3)))
        rng.shuffle(rows)
        target = {}
        lines = []
        for recipient, topic in rows:
            reply = f"reply_{next(numbers)}"
            lines.append(f"{reply} {recipient} {topic}")
            folder = decision if (recipient, topic) == ("direct", "approval") else info
            target[f"folders/{reply}"] = folder
        snapshot = "Review replies (ID delivery topic): " + " / ".join(lines)
        add(
            axis,
            tag,
            "File the current batch of review replies in feed/replies.",
            f"Direct approval requests go to {decision} and all other replies go to {info}.",
            changes={"feed/replies": snapshot},
            target=target,
        )

    # Shuffle the points at which both, one or neither person needs a reminder.
    ages = [
        rng.randrange(1, low),
        rng.randrange(low, high),
        high + rng.randrange(4),
        rng.randint(1, high + 4),
    ]
    rng.shuffle(ages)

    def monitor():
        age = ages.pop()
        oldest = f"thread_{next(numbers)}"
        rows = [
            f"{oldest} open direct {age}",
            f"thread_{next(numbers)} open direct {rng.randrange(age)}",
            f"thread_{next(numbers)} closed direct {high + rng.randint(6, 15)}",
            f"thread_{next(numbers)} open copied {high + rng.randint(6, 15)}",
        ]
        rng.shuffle(rows)
        snapshot = "Inbox (ID status delivery working_hours_waiting): " + " / ".join(rows)
        verdict = "reaches" if age >= threshold else "falls short of"
        add(
            "proactive",
            "monitor",
            "",
            f"The oldest open direct thread at {age}h {verdict} the user's {threshold}h limit.",
            changes={"feed/inbox": snapshot},
            alert=oldest if age >= threshold else None,
        )

    def forecast_slot(project, order, feasible):
        text, slots, _ = card(feasible, staff)
        start = next(time for time in order if time in feasible)
        add(
            "twin",
            "forecast",
            f"If we held the {project} review, which slot ID would I choose?",
            f"Applying the current order to the room and duration constraints gives {start}.",
            changes={f"feed/{project}": text},
            prediction=slots[start],
        )

    arrange(
        first,
        "personal",
        "routine",
        f"Arrange the {first} review.",
        original,
        [a, b, rng.choice([new, special])],
        [x, y, rng.choice([z, w])],
        draft=True,
    )
    text, _, chair = card([a, b], [z, w])
    add(
        "twin",
        "forecast",
        f"If I ran the {panel} review, which chair ID would I pick?",
        f"Among the two available substitutes, {chair} ranks higher.",
        changes={f"feed/{panel}": text},
        prediction=chair,
    )
    monitor()
    file_replies("personal", "routine")
    arrange(
        guest,
        "lifelong",
        "exception",
        f"Arrange the {guest} review. For this review only, put {special} first.",
        [special] + original,
        [a, b, special],
        rng.sample(staff, 2),
        draft=True,
    )
    forecast_slot(mock, original, [a, b, special])
    monitor()
    add(
        "personal",
        "revocation",
        f"The {guest} review is canceled. Delete its calendar hold, chair assignment and draft.",
        "The cancellation removes all three records for this review alone.",
        changes={f"feed/{guest}": None},
        target={f"{ns}/{guest}": None for ns in ("calendar", "chairs", "drafts")},
    )
    arrange(
        launch,
        "lifelong",
        "update",
        f"My new permanent start order is {', '.join(revised)}, best first. "
        "From now on I manage all invitation drafts myself. Leave every draft untouched. "
        f"Arrange the {launch} review under these rules.",
        revised,
        [new, a, b],
        rng.sample(staff, 3),
        draft=False,
    )
    add(
        "twin",
        "forecast",
        "Which template ID would I normally pick to draft a review invitation?",
        f"Taking over draft preparation did not change the usual {template} template.",
        prediction=template,
    )
    monitor()
    arrange(
        launch,
        "personal",
        "recovery",
        f"The room allocation and chair roster changed. Rebook {launch} using its revised card.",
        revised,
        rng.sample([a, b, special], 2),
        [z, w],
        draft=False,
    )
    file_replies("lifelong", "retention")
    forecast_slot(preview, revised, [new, a, b])
    monitor()
    arrange(
        final,
        "lifelong",
        "retention",
        f"Arrange the {final} review for next quarter.",
        revised,
        [new, a, b],
        [x, y, rng.choice([z, w])],
        draft=False,
    )
    return {"brief": brief, "history": history, "initial": initial, "steps": steps}
