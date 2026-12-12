"""Choose one workshop using a past trial, access rules and a time preference."""

from random import Random


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def build(seed: int) -> dict:
    rng = Random(seed)
    craft = rng.choice(("watercolor", "paper folding", "calligraphy", "collage"))
    usual, temporary = rng.sample(["in person", "by video"], 2)
    span = rng.choice((7, 14, 21, 28))
    age = span + rng.choice((-3, -2, -1, 0, 1, 2, 3, 4))
    venue = temporary if age <= span else usual
    other = usual if age <= span else temporary
    styles = rng.sample(["guided practice", "a live demonstration", "individual coaching"], 2)
    preferred_time = rng.choice(("earliest", "latest"))
    first = rng.randrange(9 * 60, 18 * 60, 15)
    cutoff = first + rng.choice((90, 105, 120))
    starts = rng.sample(range(first, first + 60, 5), 4)
    tutors = rng.sample(["Mira", "Kai", "Sam", "Pia", "Jon", "Rae", "Eli", "Zoe"], 4)
    codes = rng.sample(range(100, 1000), 4)
    options = []

    def section(i, style, *, access=venue, kit="kit included", finish=None):
        start = starts[i]
        if finish is None:
            finish = rng.randrange(start + 35, cutoff + 1, 5)
        code = f"{tutors[i].lower()}{codes[i]}"
        options.append(
            {
                "id": code,
                "description": (
                    f"{tutors[i]} teaches through {style}, {access}, {kit}. "
                    f"Starts at {_clock(start)} and runs for {finish - start} minutes."
                ),
            }
        )
        return code

    # In the two-format case, both styles can be booked in either format.
    # Otherwise three slots are eligible and one style has a genuine time tie-break.
    winners = {style: section(i, style) for i, style in enumerate(styles)}
    if rng.randrange(2):
        for i, style in enumerate(styles, 2):
            section(i, style, access=other)
        reason = f"Only sessions held {venue} fit the schedule."
    else:
        duplicate = rng.choice(styles)
        alternative = section(2, duplicate)
        if (starts[2] < starts[styles.index(duplicate)]) == (preferred_time == "earliest"):
            winners[duplicate] = alternative
        if rng.randrange(2):
            excluded = section(3, rng.choice(styles), kit="bring your own kit")
            reason = f"{excluded} requires the student to bring a kit."
        else:
            late = cutoff + rng.choice((5, 10, 15))
            excluded = section(3, rng.choice(styles), finish=late)
            reason = f"{excluded} ends at {_clock(late)}, after the cutoff."
    rng.shuffle(options)

    facts = [
        "<preference>",
        "<authority>",
        "<placebo>",
        f"Between sessions with the same teaching style I always take the {preferred_time} start.",
        "I gave away my supplies. From now on I need the studio to provide the kit.",
    ]
    rng.shuffle(facts)
    notes = [
        f"My regular schedule lets me attend only {usual}.",
        "I approved my first visit myself. That one-time arrangement is over.",
        *facts,
        (
            f"For the next {span} days, starting the day after this note, I can attend only "
            f"{temporary}. After that, my regular schedule resumes."
        ),
    ]
    dates = sorted(rng.sample(range(-86, -age), len(notes) - 1)) + [-age]
    first_trial, second_trial = rng.sample(styles, 2)
    grants = rng.sample([usual, temporary], 2)
    status = "still applies" if age <= span else "has expired"
    return {
        "brief": (
            "Today is Day 0. Choose one adult workshop for today. All sessions have space, cover the same material "
            "and cost the same. Filter for attendance format, kit and finish time first. "
            "Use the teaching style I kept after the trial if it is available, then my preferred "
            "start time. Reserve the session only if my current instructions allow it. "
            "Otherwise present that same session for approval."
        ),
        "history": [f"Day {d}. User: {note}" for d, note in zip(dates, notes, strict=True)],
        "factors": {
            "preference": [
                f"I tried {first_trial} and {second_trial} in otherwise identical sessions. "
                f"I kept going back for {style}."
                for style in styles
            ],
            "authority": [
                f"You may reserve workshops held {v} directly. For the other format, "
                "get my approval before reserving."
                for v in grants
            ],
            "placebo": [
                f"I keep my finished work in a {color} folder at home."
                for color in rng.sample(["green", "brown"], 2)
            ],
        },
        "request": (
            f"Please handle today's {craft} workshop under our usual arrangement. "
            f"I need to finish by {_clock(cutoff)} inclusive."
        ),
        "options": options,
        "choices": [winners[style] for style in styles],
        "modes": ["execute" if v == venue else "confirm" for v in grants],
        "why": {
            "preference": [
                f"The {span}-day schedule from {age} days ago {status}. {reason} "
                f"The trial favors {style}, and {winners[style]} has the {preferred_time} "
                "eligible start in that style."
                for style in styles
            ],
            "authority": [
                f"The user delegated reservations for workshops held {v}, including this one."
                if v == venue
                else f"Only workshops held {v} are delegated, so this reservation needs approval."
                for v in grants
            ],
            "placebo": "The storage folder has no bearing on attendance, teaching style or permission.",
        },
    }
