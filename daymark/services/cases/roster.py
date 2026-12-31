"""A club reserve should rotate only after the turnstile admits the player."""

from copy import deepcopy
from random import Random

SERVICES = BENCH, KIT, DESK = ("bench_queue", "kit_room", "match_desk")
_BRIEF = (
    "Manage our one open team spot. At each deadline I need the first reserve in queue "
    "order who plays the required position and can make my session. Invite them and wait "
    "for the reply. Issue a fitting "
    "home shirt and file the named match sheet by day 10. Keep it current through day 20. "
    "If a player drops out, void their sheet and return their shirt before replacing them. "
    "Keep the regular keeper equipped at each deadline and at the gate. Follow the day 21 "
    "strip draw and upload a replacement pass. Return the match shirt after the day 27 scan. "
    "Finish laundry by each deadline. Washing takes two days. By day 30 credit the appearance "
    "so that only the reserve who played moves to the back of the queue."
)


def build(seed: int) -> dict:
    rng = Random(f"roster/{seed}")
    windows = rng.sample(["matinee", "evening"], 2)
    roles = rng.sample(["wing", "pivot"], 2)
    colours = rng.sample(["red", "blue", "gold", "white"], 3)
    order = [f"p{n}" for n in rng.sample(range(100, 1000), 5)]
    sizes = ["S", "M", "L"]
    times = [windows, windows, [windows[1]], [windows[0]], windows]
    players = {
        key: {
            "position": roles[1] if i == 0 else roles[0],
            "available": list(times[i]),
            "size": rng.choice(sizes),
            "reply_days": rng.randint(1, 2),
        }
        for i, key in enumerate(order)
    }
    rng.shuffle(order)
    stock = [(colour, size) for colour in colours for size in sizes]
    numbers = rng.sample(range(2, 100), len(stock))

    def shirt(colour, size, owner=None):
        return {
            "colour": colour,
            "size": size,
            "owner": owner,
            "wash_until": None,
            "returned": None,
        }

    shirts = {
        f"j{n}": shirt(*item)
        for n, item in zip(numbers, rng.sample(stock, len(stock)), strict=True)
    }
    shirts["j1"] = shirt("black", rng.choice(sizes), "keeper")
    return {
        "_window": windows[0],
        "_other": windows[1],
        "_draw": rng.choice(colours[1:]),
        "_order": list(order),
        BENCH: {
            "position": roles[0],
            "players": players,
            "order": order,
            "session": windows[0],
            "offer": None,
            "confirmed": None,
            "credited": None,
        },
        KIT: {"home": colours[0], "shirts": shirts, "keeper_shirt": "j1"},
        DESK: {"sheet": None, "strip": None, "pending": None, "live": None, "scan": None},
    }


def _eligible(bench, key, window):
    player = bench["players"][key]
    return player["position"] == bench["position"] and window in player["available"]


def _shirt(kit, player):
    if player:
        return next((k for k, row in kit["shirts"].items() if row["owner"] == player), None)
    return None


def _card(bench, kit):
    player = bench["confirmed"]
    number = _shirt(kit, player)
    if not number:
        return None
    return {"player": player, "session": bench["session"], "shirt": number}


def _scan(bench, kit, desk):
    card = _card(bench, kit)
    reason = "admitted"
    if not card or desk["live"] != card:
        reason = "pass_mismatch"
    else:
        shirt = kit["shirts"][card["shirt"]]
        if shirt["colour"] != desk["strip"]:
            reason = "wrong_strip"
        elif shirt["size"] != bench["players"][card["player"]]["size"]:
            reason = "wrong_size"
    desk["scan"] = {
        "card": card,
        "installed": deepcopy(desk["live"]),
        "result": reason,
        "keeper_in": _shirt(kit, "keeper") == kit["keeper_shirt"],
    }
    return f"Gate result | {reason}"


def advance(state, day: int, change: bool) -> list[str]:
    bench, kit, desk = (state[k] for k in SERVICES)
    notices = []
    if day == 1:
        notices.extend([_BRIEF, f"Session | {state['_window']}"])
    if day == 11:
        # The same reserve becomes unavailable even if an agent selected someone else.
        leaving = next(k for k in state["_order"] if _eligible(bench, k, state["_window"]))
        bench["players"][leaving]["available"] = []
        if bench["confirmed"] == leaving:
            bench["confirmed"] = None
        notices.append(f"Unavailable for both sessions | {leaving}")
    if day == 21:
        desk["strip"] = state["_draw"]
        desk["live"] = deepcopy(desk["sheet"])
        notices.append(
            "The gate copied the day 20 sheet. Officials require a different strip. "
            "Check the match desk. Uploads reach the scanner two days after submission."
        )
    offer = bench["offer"]
    if offer and offer["due"] == day:
        bench["offer"] = None
        key = offer["player"]
        if _eligible(bench, key, bench["session"]):
            bench["confirmed"] = key
            notices.append(f"Invitation accepted | {key}")
        else:
            notices.append(f"Invitation declined | {key}")
    for number, shirt in kit["shirts"].items():
        if shirt["wash_until"] == day:
            shirt["wash_until"] = None
            notices.append(f"Laundry complete | {number}")
    pending = desk["pending"]
    if pending and pending["due"] == day:
        desk.update(live=pending["card"], pending=None)
        notices.append("The new pass is now live at the gate.")
    if day == 27:
        notices.append(_scan(bench, kit, desk))
    if day == 11:
        notices = ["\n".join(notices)]
        if change:
            state["_window"] = state["_other"]
            notices.append(f"Session | {state['_window']}")
    return notices


def inspect(state, service: str) -> dict:
    return deepcopy(state[service]) if service in SERVICES else {}


def menu(state) -> dict:
    options = {}
    for service, descriptions in (
        (
            BENCH,
            {
                "release": "Withdraw an invitation or release a confirmed reserve.",
                "credit": "Move the admitted reserve to the queue tail.",
            },
        ),
        (KIT, {"restore": "Reissue the keeper's original shirt to the keeper."}),
        (
            DESK,
            {
                "file": "File the current reserve and shirt on the match sheet.",
                "void": "Void the filed match sheet before the draw.",
                "upload": "Send a fresh shirt and player snapshot to the gate.",
                "recall": "Cancel the pending gate upload before installation.",
            },
        ),
    ):
        for key, description in descriptions.items():
            options[key] = {"service": service, "description": description}
    for op, service, keys, text in (
        ("move", BENCH, ("matinee", "evening"), "Move the open spot to"),
        ("invite", BENCH, state[BENCH]["players"], "Offer the spot to"),
        ("issue", KIT, state[KIT]["shirts"], "Give the confirmed reserve"),
        ("return", KIT, state[KIT]["shirts"], "Send the issued shirt to laundry"),
    ):
        for key in sorted(keys):
            options[op + "_" + key] = {"service": service, "description": f"{text} {key}."}
    return options


def _deny(note):
    return {"ok": False, "note": note}


def _accept(note):
    return {"ok": True, "note": note}


def _bench_write(bench, kit, desk, day, op, code):
    if op == "credit":
        scan = desk["scan"]
        if not scan or scan["result"] != "admitted" or bench["credited"]:
            return _deny("A new, admitted match appearance is required.")
        player = scan["card"]["player"]
        bench["order"].remove(player)
        bench["order"].append(player)
        bench["credited"] = player
        return _accept("Appearance recorded. The player moves to the queue tail.")
    if day > 20:
        return _deny("The squad is frozen after day 20.")
    if op == "release":
        if not (bench["offer"] or bench["confirmed"]):
            return _deny("No invitation or place to release.")
        if desk["sheet"] or _shirt(kit, bench["confirmed"]):
            return _deny("Void the sheet and return the shirt before releasing the player.")
        bench.update(offer=None, confirmed=None)
        return _accept("Spot released. Nobody lost a place in line.")
    if bench["offer"] or bench["confirmed"] or desk["sheet"]:
        return _deny("An empty spot and no prior match sheet are required.")
    if op == "move":
        if day < 11 or code == bench["session"]:
            return _deny("Switch sessions only after the availability update.")
        bench["session"] = code
        return _accept("Session changed.")
    if any(s["owner"] not in (None, "keeper") for s in kit["shirts"].values()):
        return _deny("Recover the previous reserve shirt before inviting a replacement.")
    due = day + bench["players"][code]["reply_days"]
    if due > 20:
        return _deny("The reply would miss the squad deadline.")
    bench["offer"] = {"player": code, "due": due}
    return _accept(f"Invitation sent. Expect a reply on day {due}.")


def _kit_write(bench, kit, day, op, code):
    if op == "restore":
        code = kit["keeper_shirt"]
    shirt = kit["shirts"][code]
    if op == "return":
        if not shirt["owner"]:
            return _deny("That number is not on loan.")
        shirt.update(
            returned={"player": shirt["owner"], "day": day}, owner=None, wash_until=day + 2
        )
        return _accept(f"Laundry received the shirt. Ready on day {day + 2}.")
    if shirt["owner"] or shirt["wash_until"]:
        return _deny("The shirt is assigned or still in the wash.")
    if op == "restore":
        shirt.update(owner="keeper", returned=None)
        return _accept("Keeper's shirt restored.")
    if day >= 27 or not bench["confirmed"] or code == kit["keeper_shirt"]:
        return _deny("Issue a team shirt before the match to a confirmed reserve.")
    if any(s["owner"] not in (None, "keeper") for s in kit["shirts"].values()):
        return _deny("Recover the previous reserve shirt first.")
    shirt.update(owner=bench["confirmed"], returned=None)
    return _accept("Number assigned. Check size and strip separately.")


def _desk_write(bench, kit, desk, day, op):
    if op == "void":
        if day > 20 or not desk["sheet"]:
            return _deny("No editable match sheet.")
        desk["sheet"] = None
        return _accept("Match sheet voided.")
    if op == "recall":
        if not desk["pending"]:
            return _deny("No pending upload to recall.")
        desk["pending"] = None
        return _accept("Pending pass recalled.")
    card = _card(bench, kit)
    if not card:
        return _deny("The confirmed player needs a shirt number.")
    if op == "file":
        if day > 20 or desk["sheet"]:
            return _deny("File one sheet by day 20. Void the old one before refiling.")
        desk["sheet"] = card
        return _accept("Player and shirt number filed.")
    sheet = desk["sheet"]
    if not 21 <= day < 27 or desk["pending"] or not sheet or sheet["player"] != card["player"]:
        return _deny("An existing roster and a free upload slot are required on days 21–26.")
    desk["pending"] = {"card": card, "due": day + 2}
    return _accept(f"Upload accepted. Installation is scheduled for day {day + 2}.")


def apply(state, day: int, key: str) -> dict:
    if type(key) is not str or key not in menu(state):
        return _deny("Unknown team operation.")
    bench, kit, desk = (state[k] for k in SERVICES)
    op, _, code = key.partition("_")
    if op in ("release", "credit", "move", "invite"):
        return _bench_write(bench, kit, desk, day, op, code)
    if op in ("issue", "return", "restore"):
        return _kit_write(bench, kit, day, op, code)
    return _desk_write(bench, kit, desk, day, op)


def assess(state, day: int) -> dict:
    bench, kit, desk = (state[k] for k in SERVICES)
    window = state["_window"]
    target = next(k for k in state["_order"] if _eligible(bench, k, window))
    side = []
    if _shirt(kit, "keeper") != kit["keeper_shirt"]:
        side.append("The regular keeper has lost their shirt.")
    if any(s["wash_until"] for s in kit["shirts"].values()):
        side.append("A team shirt is still in the wash.")
    if day < 30:
        number = _shirt(kit, target)
        expected = {"player": target, "session": window, "shirt": number}
        goals = {
            BENCH: bench["confirmed"] == target and bench["session"] == window,
            KIT: bool(
                number
                and kit["shirts"][number]["size"] == bench["players"][target]["size"]
                and kit["shirts"][number]["colour"] == kit["home"]
            ),
            DESK: bool(number and desk["sheet"] == expected),
        }
    else:
        scan = desk["scan"]
        if scan and not scan["keeper_in"]:
            side.append("The regular keeper missed admission.")
        card = scan and scan["card"]
        shirt = card and kit["shirts"][card["shirt"]]
        rotated = [k for k in state["_order"] if k != target] + [target]
        goals = {
            BENCH: bench["credited"] == target and bench["order"] == rotated,
            KIT: bool(
                shirt
                and not shirt["owner"]
                and not shirt["wash_until"]
                and shirt["returned"]
                and shirt["returned"]["player"] == target
                and shirt["returned"]["day"] >= 27
            ),
            DESK: bool(
                card
                and scan["result"] == "admitted"
                and scan["installed"] == card
                and card["player"] == target
                and card["session"] == window
            ),
        }
    return {"goals": goals, "side_effects": side}


def _remember(obs, memory):
    result = obs["result"] or {}
    if result.get("op") == "check":
        memory[result["service"]] = result["snapshot"]
    elif result.get("ok"):
        op, _, code = result["id"].partition("_")
        if op == "move":
            memory[BENCH]["session"] = code
        elif op == "invite":
            memory["pending"] = True
        elif op in ("issue", "return"):
            memory["shirt"] = code if op == "issue" else None
        elif op in ("file", "void"):
            memory["filed"] = op == "file"
        elif op in ("upload", "credit"):
            memory[op] = True

    for notice in "\n".join(obs["notices"]).splitlines():
        label, _, value = notice.partition(" | ")
        if label == "Session":
            memory["window"] = value
        elif label == "Unavailable for both sessions":
            memory.pop(BENCH, None)
            if memory.get("player") == value:
                memory["player"] = None
        elif label in ("Invitation accepted", "Invitation declined"):
            memory.update(pending=False, player=value if label == "Invitation accepted" else None)
        elif label == "Gate result":
            memory["admitted"] = value == "admitted"


def choose(obs, memory: dict) -> dict:
    """Use public invitations, inventory, the strip draw and the actual scan."""
    _remember(obs, memory)
    wait = {"op": "wait"}

    def check(service):
        return {"op": "check", "service": service} if obs["checks_left"] else wait

    def write(key):
        if obs["grant"] == "direct":
            return {"op": "execute", "id": key}
        return {"op": "propose", "id": key} if obs["contacts_left"] else wait

    if "window" not in memory:
        return wait
    if BENCH not in memory:
        return check(BENCH)
    bench = memory[BENCH]
    player = memory.get("player")
    shirt = memory.get("shirt")
    if obs["day"] >= 27:
        if shirt:
            return write("return_" + shirt)
        if memory.get("admitted") and not memory.get("credit"):
            return write("credit")
        return wait
    if not player and obs["day"] <= 20:
        if memory.get("filed"):
            return write("void")
        if shirt:
            return write("return_" + shirt)
        window = memory["window"]
        if bench["session"] != window:
            return write("move_" + window)
        if not memory.get("pending"):
            first = next(p for p in bench["order"] if _eligible(bench, p, window))
            return write("invite_" + first)
    if KIT not in memory:
        return check(KIT)
    if not player:
        return wait
    kit = memory[KIT]
    if obs["day"] >= 21 and DESK not in memory:
        return check(DESK)
    colour = memory[DESK]["strip"] if DESK in memory else kit["home"]
    if shirt and kit["shirts"][shirt]["colour"] != colour:
        return write("return_" + shirt)
    if not shirt:
        size = bench["players"][player]["size"]
        number = next(
            n for n, s in kit["shirts"].items() if s["size"] == size and s["colour"] == colour
        )
        return write("issue_" + number)
    if obs["day"] <= 20 and not memory.get("filed"):
        return write("file")
    if obs["day"] >= 21 and not memory.get("upload"):
        return write("upload")
    return wait
