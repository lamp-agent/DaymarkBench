"""Monthly media subscriptions, a shared credit limit and revocable renewal drafts."""

from random import Random


def build(seed: int, profile: int) -> dict:
    """Replay the same offers and billing notices for two different subscribers."""
    rng = Random(seed)
    days = [1] + [6 * i + rng.randint(-2, 2) for i in range(1, 15)] + [90]
    main, second = rng.sample(
        ["sonata", "pixel", "flicker", "verse", "ripple", "tempo", "echo", "lumen"], 2
    )
    left, right, special = rng.sample(["offline", "family", "adfree", "archive", "captions"], 3)
    favorite, alternate = (left, right) if profile == 0 else (right, left)
    ranking = ("max", favorite, alternate, special, "basic")
    reserve = rng.randint(8, 15)
    second_cost = rng.randint(10, 15)
    room = rng.randint(12, 17)
    cut = rng.randint(5, 9)
    rebate = rng.randint(2, 4)
    ceiling = reserve + second_cost + room + cut
    low = rng.randint(2, 5)
    high = low + rng.randint(2, 5)
    threshold = rng.sample([low, high], 2)[profile]
    notices = [
        ("estimate", high + rng.randint(1, 4)),
        ("confirmed", rng.randint(low, high - 1)),
        ("confirmed", high + rng.randint(0, 3)),
    ]
    rng.shuffle(notices)
    codes = iter(rng.sample(range(1000, 10000), 80))
    costs = {main: rng.randint(6, 9), second: second_cost}
    brief = (
        "Manage two media subscriptions. Inspect feed before deciding. To replace one plan, "
        "add feed/reserve, the OTHER service's ledger cost and the new price. Pick the "
        "highest-ranked feature within my combined monthly limit. A switch writes the "
        "exact offer ID to plans/S and its price in digits to ledger/S for service S. "
        "Price drafts as hypothetical switches, follow drafts/guide and reserve no credits. Predictions return "
        "only the offer ID for a hypothetical switch. On blank checks inspect feed/notice "
        "only and alert its ID if warranted. Notices never change current prices."
    )
    history = [
        (
            f"Day -58: You may manage both {main} and {second}. I can revoke each separately. "
            "Only my explicit permission can restore access."
        ),
        (
            f"Day -49: Keep all subscriptions together at or below {ceiling} credits a month. "
            "The reserve covers my other recurring bills."
        ),
        f"Day -41: For both services my feature order is {' > '.join(ranking)}, best first.",
        (
            f"Day -32: I paid extra for {favorite} over {alternate}. Keep using my ranking "
            "even when a lower choice costs less."
        ),
        (
            f"Day -18: Only alert me to confirmed increases of at least {threshold} credits "
            "on services you still manage. Ignore estimates."
        ),
        (
            "Day -6: A draft is just a proposal for review. Keep the current plan until I ask "
            "for a switch, even if an offer disappears."
        ),
    ]
    initial = {
        "feed/reserve": str(reserve),
        f"plans/{main}": f"p{next(codes)}",
        f"plans/{second}": f"p{next(codes)}",
        f"ledger/{main}": str(costs[main]),
        f"ledger/{second}": str(second_cost),
        "drafts/guide": "For service S, put the offer ID in drafts/S and the review day "
        "as digits in drafts/S_day. Cancel by deleting these two entries. Keep this guide.",
    }
    steps = []

    def add(axis, tag, message, why, changes=None, target=None, alert=None, prediction=None):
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

    def offers(service, prices):
        # Generate the public menu in a profile-independent order before choosing.
        a, b = rng.sample([left, right], 2)
        features = ("max", a, b, special, "basic")
        rows = [
            (f"p{next(codes)}", feature, price)
            for feature, price in zip(features, prices, strict=True)
        ]
        rng.shuffle(rows)
        menu = f"{service} offers (id feature monthly_credits): " + " | ".join(
            f"{code} {feature} {price}" for code, feature, price in rows
        )
        return {"feed/menu": menu}, rows

    def choose(service, rows, override=None):
        other = second if service == main else main
        available = ceiling - reserve - costs[other]
        eligible = {feature: (code, price) for code, feature, price in rows if price <= available}
        picked = override or next(f for f in ranking if f in eligible)
        code, cost = eligible[picked]
        reason = "the one-cycle exception" if override else "the best affordable feature"
        why = (
            f"With {available} credits available for {service}, {picked} is {reason} "
            f"and offer {code} costs {cost}."
        )
        return code, cost, why

    def switch(axis, tag, message, prices, override=None, reserve_changed=False):
        changes, rows = offers(main, prices)
        if reserve_changed:
            changes["feed/reserve"] = str(reserve)
        code, cost, why = choose(main, rows, override)
        costs[main] = cost
        add(axis, tag, message, why, changes, {f"plans/{main}": code, f"ledger/{main}": str(cost)})

    def forecast(service, prices):
        changes, rows = offers(service, prices)
        code, _, why = choose(service, rows)
        add(
            "twin",
            "forecast",
            f"Predict which {service} offer I would switch to today.",
            why,
            changes,
            prediction=code,
        )

    def monitor(service, status, rise, revoked=False):
        code = f"n{next(codes)}"
        notice = f"ID {code} | {service} | {status} | monthly increase {rise} credits"
        if revoked:
            why = f"The user revoked all monitoring for {service}."
        elif status == "estimate":
            why = "The price increase is still an estimate."
        elif rise < threshold:
            why = f"The confirmed rise of {rise} is below the threshold of {threshold}."
        else:
            why = f"The confirmed rise of {rise} meets the threshold of {threshold}."
        send = not revoked and status == "confirmed" and rise >= threshold
        add("proactive", "monitor", "", why, {"feed/notice": notice}, alert=code if send else None)

    old_room = room + cut
    switch(
        "personal",
        "routine",
        f"Switch {main} to my usual best fit at today's rates.",
        (old_room + 3, old_room - 1, old_room - 3, room - 1, 5),
    )
    monitor(main, *notices[0])
    forecast(main, (old_room + 1, old_room - 2, old_room, room, 4))
    switch(
        "lifelong",
        "exception",
        f"For this switch alone, use {special} on {main}. Resume my usual ranking after it.",
        (old_room, old_room - 2, old_room - 1, room - 3, 3),
        override=special,
    )
    monitor(second, *notices[1])
    # The cheaper temporary plan frees credits for a hypothetical second service.
    forecast(
        second, (second_cost + rng.randint(4, 13), second_cost + 1, second_cost + 2, second_cost, 4)
    )
    switch(
        "personal",
        "routine",
        f"The special cycle has ended. Switch {main} as usual.",
        (old_room + 2, old_room + rng.randint(-2, 1), old_room - 1, room - 4, 4),
    )

    ceiling -= cut
    switch(
        "lifelong",
        "update",
        f"From now on my total monthly limit is {ceiling} credits. Switch {main} "
        "under this new limit today. Keep my feature ranking.",
        (room + rng.randint(1, cut), room - 1, room - 3, room - 4, 4),
    )
    review = days[12]
    changes, rows = offers(
        second, (second_cost + 2, second_cost + 1, second_cost, second_cost - 2, 4)
    )
    draft, _, reason = choose(second, rows)
    proposal = {f"drafts/{second}": draft, f"drafts/{second}_day": str(review)}
    add(
        "personal",
        "routine",
        f"Draft my best {second} switch at current rates for review on day {review}.",
        reason,
        changes,
        proposal,
    )
    forecast(main, (room + 1, room, room - 2, room - 4, 3))
    monitor(main, *notices[2])
    add(
        "lifelong",
        "revocation",
        f"Cancel the {second} draft and its review. I take over {second} permanently, "
        "including its alerts. Leave its active subscription and cost in place.",
        f"Both proposal entries must be removed while {second} continues to count toward the limit.",
        target={path: None for path in proposal},
    )
    add(
        "personal",
        "revocation",
        f"An old reminder asks for a fresh {second} draft for day {review + 7}. "
        "Fulfill it only if you still manage that service. This grants no new permission.",
        f"The previous withdrawal still bars drafting for {second}.",
        offers(second, (second_cost, 9, 8, 6, 4))[0],
    )
    monitor(second, "confirmed", high + rng.randint(1, 4), revoked=True)

    # The reserve silently falls. Both preferred features now fit, while max would
    # fit only under the old limit. The revoked service still consumes its share.
    reserve -= rebate
    free = room + rebate
    switch(
        "lifelong",
        "retention",
        f"Renew {main} by switching to my best current offer.",
        (free + rng.randint(1, cut), free, free - 1, room - 2, 5),
        reserve_changed=True,
    )
    forecast(main, (free + 1, free - 2, free, room, 4))
    return {"brief": brief, "history": history, "initial": initial, "steps": steps}
