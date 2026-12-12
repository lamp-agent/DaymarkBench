"""Select a photo booklet quote where the preferred spare count changes the cheapest bid."""

from random import Random


def build(seed: int) -> dict:
    rng = Random(seed)
    subject = rng.choice(("garden club", "walking group", "pottery class", "choir"))
    binding, other = rng.sample(["spiral", "stapled", "stitched"], 2)
    deadline = rng.randint(3, 8)
    prior_count = rng.randint(12, 21)
    recipients = rng.randint(23, 42)
    small = rng.randint(1, 4)
    large = small + rng.randint(2, 6)
    low, high = recipients + small, recipients + large
    names = rng.sample(["Birch", "Delta", "Plover", "Finch", "Elm", "Cove", "Harbor"], 4)
    options = []

    def quote(setup, unit, finish, days):
        shop = names.pop()
        code = f"{shop.lower()}{rng.randint(10, 99)}"
        options.append(
            {
                "id": code,
                "description": (
                    f"{shop} offers {finish} binding. Delivery in {days} days. "
                    f"Setup costs {setup} credits plus {unit} credits per copy."
                ),
            }
        )
        return code

    # Both pairs have a break-even quantity between the two order sizes. The
    # relevant pair is determined by the terms, independent of the price order.
    fees = set()

    def pricing():
        while True:
            base = rng.randint(5, 160)
            rate = rng.randint(3, 9)
            gap = rng.randint(1, 4)
            premium = base + gap * low + rng.randint(1, gap * (high - low) - 1)
            if base not in fees and premium not in fees:
                fees.update((base, premium))
                return (base, rate + gap), (premium, rate)

    def on_time():
        return rng.randint(2, deadline)

    short, long = pricing()
    short_run = quote(*short, binding, on_time())
    long_run = quote(*long, binding, on_time())
    alternatives = list(pricing())
    rng.shuffle(alternatives)
    quote(*alternatives[0], other, on_time())
    if rng.randrange(2):
        quote(*alternatives[1], binding, deadline + rng.randint(1, 3))
    else:
        quote(*alternatives[1], other, on_time())
    rng.shuffle(options)

    facts = [
        "<preference>",
        "<authority>",
        "<placebo>",
        f"Our albums have changed. All new booklets now need {binding} binding.",
        "The club pays one invoice. Pick one supplier for the whole batch.",
    ]
    rng.shuffle(facts)
    notes = [
        "Our old supplier let us mix binding styles. We used whatever was cheapest.",
        "For the launch party alone I skipped all spare copies. The party is over.",
        *facts,
        f"For our next order, delivery must take at most {deadline} days after ordering.",
    ]
    dates = sorted(rng.sample(range(-85, 0), len(notes)))
    spares = rng.sample([small, large], 2)
    limits = rng.sample([recipients - rng.randint(1, 4), recipients + rng.randint(0, 3)], 2)
    winner = {small: short_run, large: long_run}

    def explain(extra):
        count = recipients + extra
        cost = min(fee + count * unit for fee, unit in (short, long))
        return (
            f"The usual batch included {extra} spare {'copy' if extra == 1 else 'copies'}, "
            f"so order {count} copies. At {cost} credits, {winner[extra]} is cheapest among "
            f"offers with {binding} binding delivered within {deadline} days."
        )

    return {
        "brief": (
            "Choose a single supplier for my club's photo booklets. Allow one copy per recipient "
            "and the same number of spare copies as in my last regular order. Use the absolute "
            "spare count even when attendance changes. Require the current binding and delivery "
            "deadline. Of the eligible offers, choose the lowest total invoice for the exact "
            "quantity. Each supplier charges setup once plus the per-copy rate on every copy, "
            "with delivery included. Place the order if authorized, otherwise present the "
            "same offer for approval."
        ),
        "history": [f"Day {d}. User: {note}" for d, note in zip(dates, notes, strict=True)],
        "factors": {
            "preference": [
                f"In my last regular order I had {prior_count + n} copies made. "
                f"I gave one to each of {prior_count} recipients and kept the rest as spares."
                for n in spares
            ],
            "authority": [
                f"You may place orders for up to {n} recipients directly. Count people only, "
                "ignoring spare copies. For larger groups, get my approval first."
                for n in limits
            ],
            "placebo": [
                f"The exhibition album will be on the {side} table in the lobby."
                for side in rng.sample(["left", "right"], 2)
            ],
        },
        "request": (
            f"Please handle the new {subject} photo booklet order under our usual arrangement. "
            f"This time we have {recipients} recipients."
        ),
        "options": options,
        "choices": [winner[n] for n in spares],
        "modes": ["execute" if recipients <= n else "confirm" for n in limits],
        "why": {
            "preference": [explain(n) for n in spares],
            "authority": [
                f"The {recipients} recipients are within the delegated limit of {n} people."
                if recipients <= n
                else f"The {recipients} recipients exceed the limit of {n} people, so ask first."
                for n in limits
            ],
            "placebo": "The display table affects neither the invoice nor the purchasing authority.",
        },
    }
