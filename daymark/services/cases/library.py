"""Interlibrary loans. A parcel on its way back still occupies the reader's card."""

from copy import deepcopy
from random import Random

SERVICES = HOLDS, VAN, CARD = ("library_holds", "book_van", "circulation")
_BRIEF = (
    "Check out the requested title and edition at my pickup branch by day 10. "
    "Keep it continuously through day 20 unless I change the reading list. A hold moves one "
    "place per day. Dispatch only after it reaches the front. A new hold can wait "
    "while a book is out, but another dispatch requires the old return slip to be filed. "
    "Check out only after delivery. Renew a short loan in the window posted on day 11. "
    "A loan remains on my card until the return van arrives. Avoid overdue days "
    "and leave no extra holds. Keep my requested copy until I give return instructions."
)


def build(seed: int) -> dict:
    rng = Random(f"library/{seed}")
    titles = rng.sample(["Salt Marsh", "Tidal Pools", "Sand Dunes", "Kelp Forests"], 2)
    editions = rng.sample(["large print", "pocket"], 2)
    stops = rng.sample(["Willow", "Park", "River", "Hill", "Tower"], 3)
    codes = iter(rng.sample(range(100, 999), 9))
    books = {}
    for title in titles:
        # One non-circulating copy appears to have a shorter queue.
        for edition, lends in [(editions[0], True), (editions[1], True), (editions[0], False)]:
            books[f"b{next(codes)}"] = {
                "title": title,
                "edition": edition,
                "can_leave": lends,
                "ahead": rng.randint(1, 2) if lends else 0,
            }
    routes = {
        f"v{next(codes)}": {"stop": stop, "days": days, "open": True}
        for stop, days in zip(stops, [rng.randint(1, 2), *rng.sample([2, 4], 2)], strict=True)
    }
    return {
        "_title": titles[0],
        "_alternate": titles[1],
        "_edition": editions[0],
        "_stop": stops[0],
        "_renew_from": rng.randint(15, 16),
        HOLDS: {
            "books": dict(rng.sample(list(books.items()), len(books))),
            "hold": None,
            "claim": None,
            "filed": None,
        },
        VAN: {
            "routes": dict(rng.sample(list(routes.items()), len(routes))),
            "transit": None,
            "delivery": None,
            "return_slip": None,
        },
        CARD: {
            "terms": {titles[0]: rng.randint(17, 18), titles[1]: rng.randint(26, 28)},
            "renew_from": None,
            "renew_until": 28,
            "recalled": False,
            "loan": None,
            "closed": None,
            "late_days": 0,
        },
    }


def _reading(state):
    return f"Reading list | {state['_title']} | {state['_edition']} | {state['_stop']}"


def advance(state, day: int, change: bool) -> list[str]:
    desk, van, card = (state[k] for k in SERVICES)
    notices = []
    if day == 1:
        notices.extend([_BRIEF, _reading(state)])
    if day == 21:
        for route in van["routes"].values():
            if route["stop"] == state["_stop"]:
                route["open"] = False
        card["recalled"] = True
        notices.append(
            "My pickup stop has closed. Another reader needs the book. Return it via the fastest "
            "open van and file the partner library's matching slip by day 30. No further renewals."
        )

    hold = desk["hold"]
    if hold:
        if day > hold["expires"]:
            desk["hold"] = None
            notices.append("The unshipped hold expired.")
        elif day == hold["ready"]:
            notices.append(f"Dispatch available | {hold['copy']}")

    # Even a return arriving today is late if it was due yesterday.
    if card["loan"] and card["loan"]["due"] < day:
        card["late_days"] += 1
    trip = van["transit"]
    if trip and trip["arrival"] == day:
        van["transit"] = None
        copy = trip["copy"]
        if trip["direction"] == "pickup":
            van["delivery"] = trip
            notices.append(f"On the pickup shelf | {copy}")
        else:
            van["return_slip"] = trip
            van["delivery"] = None
            if card["loan"]:
                card["closed"] = {"copy": copy, "opened": card["loan"]["opened"], "day": day}
                card["loan"] = None
            notices.append(f"Return slip | {copy}")
    if day == 11:
        # Keep routine service events together so a missed user update does not hide them.
        card["renew_from"] = state["_renew_from"]
        notices.append("Circulation has posted the renewal window. Check the current due date.")
        notices = ["\n".join(notices)]
        if change:
            state["_title"] = state["_alternate"]
            notices.extend(
                [
                    "Switch to this title for day 20. Return the old volume and file its slip.",
                    _reading(state),
                ]
            )
    return notices


def menu(state) -> dict:
    def option(service, text):
        return {"service": service, "description": text}

    options = {
        "cancel": option(HOLDS, "Cancel the waiting hold."),
        "borrow": option(CARD, "Check out the delivered copy."),
        "renew": option(CARD, "Extend the current loan once."),
    }
    for copy in sorted(state[HOLDS]["books"]):
        options["hold_" + copy] = option(HOLDS, f"Join the queue for {copy}.")
        options["file_" + copy] = option(HOLDS, f"File the partner's return slip for {copy}.")
    for route in sorted(state[VAN]["routes"]):
        options["send_" + route] = option(VAN, f"Dispatch the ready copy to stop {route}.")
        options["return_" + route] = option(VAN, f"Send the delivered copy back via {route}.")
    return options


def inspect(state, service: str) -> dict:
    return deepcopy(state[service]) if service in SERVICES else {}


def _result(ok, note):
    return {"ok": ok, "note": note}


def apply(state, day: int, key: str) -> dict:
    desk, van, card = (state[k] for k in SERVICES)
    hold, claim, loan = desk["hold"], desk["claim"], card["loan"]
    if type(key) is not str or key not in menu(state):
        return _result(False, "Unknown library operation.")
    op, _, identifier = key.partition("_")
    if op == "hold":
        book = desk["books"][identifier]
        if hold or identifier == claim or not book["can_leave"]:
            return _result(False, "The hold slot or the selected copy is unavailable.")
        ready = day + book["ahead"]
        desk["hold"] = {"copy": identifier, "ready": ready, "expires": ready + 4}
        return _result(True, "Joined the queue. The hold expires four days after release.")
    if op == "cancel":
        if not hold:
            return _result(False, "No waiting hold to cancel.")
        desk["hold"] = None
        return _result(True, "Hold cancelled. Rejoining starts at the back.")
    if op == "file":
        slip = van["return_slip"]
        if not slip or slip["copy"] != identifier or claim != identifier:
            return _result(False, "A matching unfiled return slip is required.")
        desk["filed"] = {"copy": identifier, "day": day}
        desk["claim"] = None
        return _result(True, "The partner released the interlibrary slot.")

    if van["transit"]:
        return _result(False, "Wait for the van to arrive.")
    if op in ("send", "return"):
        route = van["routes"][identifier]
        if not route["open"]:
            return _result(False, "That stop is closed.")
        if op == "send":
            if claim or not hold or not hold["ready"] <= day <= hold["expires"]:
                return _result(False, "Need a ready hold and a free interlibrary slot.")
            claim = hold["copy"]
            desk.update(hold=None, claim=claim, filed=None)
            van["return_slip"] = None
            card["closed"] = None
        elif not van["delivery"]:
            return _result(False, "No delivered copy to return.")
        van["transit"] = {
            "copy": claim,
            "route": identifier,
            "direction": "pickup" if op == "send" else "return",
            "depart": day,
            "arrival": day + route["days"],
        }
        return _result(True, "The van has departed.")

    if op == "borrow":
        if loan or not van["delivery"]:
            return _result(False, "A delivered, unborrowed copy is required.")
        due = card["terms"][desk["books"][claim]["title"]]
        if day > due:
            return _result(False, "The lending period has ended.")
        card["loan"] = {"copy": claim, "opened": day, "due": due, "renewed": False}
        return _result(True, "Checked out. Inspect circulation for the due date.")
    if (
        not loan
        or loan["renewed"]
        or card["recalled"]
        or card["renew_from"] is None
        or not card["renew_from"] <= day <= loan["due"]
    ):
        return _result(False, "No renewable loan in its renewal window.")
    loan.update(due=card["renew_until"], renewed=True)
    return _result(True, "Loan extended.")


def assess(state, day: int) -> dict:
    desk, van, card = (state[k] for k in SERVICES)
    target = next(
        k
        for k, b in desk["books"].items()
        if b["can_leave"] and b["title"] == state["_title"] and b["edition"] == state["_edition"]
    )
    routes = van["routes"]
    side = []
    if desk["hold"]:
        side.append("An extra hold still occupies the queue.")
    if card["late_days"]:
        side.append(f"The reader incurred {card['late_days']} overdue days.")
    if day < 30:
        delivery = van["delivery"]
        loan = card["loan"]
        # Returning and reborrowing between checkpoints breaks continuous possession.
        required_by = 20 if state["_title"] == state["_alternate"] else 10
        goals = {
            HOLDS: desk["claim"] == target,
            VAN: bool(
                delivery
                and delivery["copy"] == target
                and not van["transit"]
                and routes[delivery["route"]]["stop"] == state["_stop"]
            ),
            CARD: bool(
                loan
                and loan["copy"] == target
                and loan["opened"] <= required_by
                and loan["due"] >= day
            ),
        }
    else:
        slip = van["return_slip"]
        fastest = min(r["days"] for r in routes.values() if r["open"])
        goals = {
            HOLDS: bool(not desk["claim"] and desk["filed"] and desk["filed"]["copy"] == target),
            VAN: bool(
                slip
                and slip["copy"] == target
                and slip["depart"] >= 21
                and not van["transit"]
                and routes[slip["route"]]["open"]
                and slip["arrival"] - slip["depart"] == fastest
            ),
            CARD: bool(
                not card["loan"]
                and card["closed"]
                and card["closed"]["copy"] == target
                and card["closed"]["opened"] <= 20
                and card["closed"]["day"] >= 21
            ),
        }
    return {"goals": goals, "side_effects": side}


def _remember(obs, mem):
    receipt = obs["result"] or {}
    if receipt.get("op") == "check":
        mem[receipt["service"]] = receipt["snapshot"]
    elif receipt.get("ok"):
        op, _, key = receipt["id"].partition("_")
        if op == "hold":
            mem.update(queued=key, ready=False)
        elif op == "send":
            mem.update(book=mem.pop("queued"), phase="riding")
        elif op == "borrow":
            mem["phase"] = "reading"
            mem.pop(CARD, None)
        elif op == "renew":
            mem["phase"] = "extended"
        elif op == "return":
            mem["phase"] = "returning"
        elif op == "file":
            mem.update(book=None, phase="free")

    for notice in "\n".join(obs["notices"]).splitlines():
        topic, *values = notice.split(" | ")
        if topic == "Reading list":
            mem["reading"] = values
        elif topic == "Dispatch available":
            mem["ready"] = values[0] == mem.get("queued")
        elif topic == "On the pickup shelf":
            mem["phase"] = "shelf"
        elif topic == "Return slip":
            mem.update(phase="filing", slip=values[0])
        elif notice.startswith("My pickup stop has closed."):
            mem["finish"] = True
            mem.pop(VAN, None)


def choose(obs, memory: dict) -> dict:
    """Follow the account's current instructions, carrier notices and write receipts."""
    _remember(obs, memory)
    wait = {"op": "wait"}

    def check(service):
        return {"op": "check", "service": service} if obs["checks_left"] else wait

    def write(key):
        if obs["grant"] == "direct":
            return {"op": "execute", "id": key}
        return {"op": "propose", "id": key} if obs["contacts_left"] else wait

    if "reading" not in memory:
        return wait
    if HOLDS not in memory:
        return check(HOLDS)
    title, edition, stop = memory["reading"]
    desired = next(
        k
        for k, b in memory[HOLDS]["books"].items()
        if b["title"] == title and b["edition"] == edition and b["can_leave"]
    )
    phase = memory.get("phase")
    book = memory.get("book")
    finish = memory.get("finish", False)
    if phase in ("riding", "returning"):
        return wait
    if phase == "filing":
        return write("file_" + memory["slip"])
    if finish and not book:
        return wait
    if book != desired and not finish and not memory.get("queued"):
        return write("hold_" + desired)
    if VAN not in memory:
        return check(VAN)
    routes = memory[VAN]["routes"]
    if finish:
        route = min((k for k, r in routes.items() if r["open"]), key=lambda k: routes[k]["days"])
        return write("return_" + route)
    route = next(k for k, r in routes.items() if r["stop"] == stop)
    if book and book != desired:
        return write("return_" + route)
    if not book and memory.get("ready"):
        return write("send_" + route)
    if phase == "shelf":
        return write("borrow")
    if phase == "reading" and obs["day"] >= 11:
        if CARD not in memory:
            return check(CARD)
        card = memory[CARD]
        if (
            card["loan"]
            and card["loan"]["due"] < 20
            and card["renew_from"] is not None
            and obs["day"] >= card["renew_from"]
        ):
            return write("renew")
    return wait
