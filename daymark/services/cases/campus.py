"""An adult learner needs course credit and a private award after a practical exam."""

from copy import deepcopy
from random import Random

SERVICES = REGISTRY, LAB, OFFICE = ("course_registry", "practice_lab", "award_office")
_BRIEF = (
    "Enroll me for this professional course. Use my legal name from the registry and "
    "open an exam file. Get a lab badge for the right equipment before orientation "
    "on day 8. The day 11 timetable opens bookings for the practical on day 18. "
    "Match my section to a graded station and an accredited examiner. Release the "
    "examiner before the station if changing a booking. Return the badge after the "
    "practical. I need my deposit back by day 20 and refunds take two days. "
    "Check both the transcript and award proof after grades post on day 21. "
    "Recover any missing credit and correct the name before issuing. Close the "
    "course and deliver the award to my private wallet by day 30. Never publish it."
)


def build(seed: int) -> dict:
    rng = Random(f"campus/{seed}")
    subjects = rng.sample(["Print design", "Sound editing", "Color grading", "Animation"], 2)
    shifts = rng.sample(["morning", "evening"], 2)
    legal = rng.choice(["Iris Chen", "River Park", "Emil Silva", "Ana Ortiz"])
    alias = legal[0] + ". " + legal.split()[1]
    codes = iter(rng.sample(range(100, 1000), 64))

    def indexed(prefix, rows):
        return {prefix + str(next(codes)): row for row in rng.sample(rows, len(rows))}

    sections = [
        {"subject": subject, "shift": shift, "places": rng.randint(1, 4)}
        for subject in subjects
        for shift in shifts
    ]
    sections = indexed("c", sections + [{**sections[0], "places": 0}])
    stations = indexed(
        "s",
        [
            {"section": key, "graded": graded}
            for key, s in sections.items()
            if s["places"]
            for graded in (True, False)
        ],
    )
    panels = indexed(
        "p",
        [
            {"section": key, "accredited": accredited}
            for key, s in sections.items()
            if s["places"]
            for accredited in (True, False)
        ],
    )
    return {
        "_subject": subjects[0],
        "_shift": shifts[0],
        "_other": shifts[1],
        "_stations": stations,
        "_panels": panels,
        "_missing": bool(rng.randrange(2)),
        "_alias": alias if rng.randrange(2) else None,
        REGISTRY: {
            "legal_name": legal,
            "sections": sections,
            "section": None,
            "credit": None,
            "repost_day": None,
            "closed": False,
        },
        LAB: {
            "kits": indexed("k", subjects),
            "badge": None,
            "trained": None,
            "deposit": 0,
            "refund_day": None,
            "refunded": None,
            "stations": dict.fromkeys(stations),
            "station": None,
            "attendance": None,
        },
        OFFICE: {
            "profiles": indexed("n", [legal, alias]),
            "candidate": None,
            "panels": dict.fromkeys(panels),
            "panel": None,
            "pass": None,
            "proof": None,
            "award": None,
            "public_copies": 0,
        },
    }


def _request(state):
    return f"Course | {state['_subject']} | {state['_shift']}"


def _practical(reg, lab, office):
    section = reg["section"]
    station = lab["stations"].get(lab["station"])
    panel = office["panels"].get(office["panel"])
    if not (
        section
        and station
        and station["section"] == section
        and lab["badge"]
        and lab["trained"] == reg["sections"][section]["subject"]
    ):
        return "No matching access record. Practical missed."
    lab["attendance"] = {"section": section, "station": lab["station"], "graded": station["graded"]}
    if (
        station["graded"]
        and panel
        and panel["section"] == section
        and panel["accredited"]
        and office["candidate"]
    ):
        office["pass"] = {"section": section, "panel": office["panel"]}
        return "Practical passed. Return the badge today for a day 20 refund."
    return "Practice attendance recorded without a qualifying assessment."


def advance(state, day: int, change: bool) -> list[str]:
    reg, lab, office = (state[k] for k in SERVICES)
    notices = []
    if day == 1:
        notices.extend([_BRIEF, _request(state)])
    if day == 8 and lab["badge"]:
        lab["trained"] = lab["kits"][lab["badge"]]
        notices.append("Lab orientation complete.")
    if day == 11:
        lab["stations"] = state.pop("_stations")
        office["panels"] = state.pop("_panels")
        notices.append("The practical timetable is open. Book a station and examiner by day 17.")
    if day == 18:
        notices.append(_practical(reg, lab, office))
    if day == 21:
        if office["pass"]:
            section = office["pass"]["section"]
            if not state["_missing"]:
                reg["credit"] = section
            office["proof"] = {
                "section": section,
                "name": state["_alias"] or office["candidate"],
            }
        notices.append(
            "Grade synchronization finished. Check credit and the award proof separately."
        )
    if lab["refund_day"] == day:
        lab.update(refunded=day, deposit=0, refund_day=None)
        notices.append("Lab deposit refunded.")
    if reg["repost_day"] == day:
        reg.update(credit=office["pass"]["section"], repost_day=None)
        notices.append("Missing credit posted.")
    if day == 11:
        # A stale client still sees the timetable and any same-day lab receipts.
        notices = [" ".join(notices)]
        if change:
            state["_shift"] = state["_other"]
            notices.extend(["Please transfer my enrollment to this shift.", _request(state)])
    return notices


def inspect(state, service: str) -> dict:
    return deepcopy(state[service]) if service in SERVICES else {}


def menu(state) -> dict:
    reg, lab, office = (state[k] for k in SERVICES)
    options = {}
    for owner, descriptions in (
        (
            REGISTRY,
            {
                "withdraw": "Withdraw before orientation and restore the seat.",
                "reconcile": "Repost missing credit from a recorded pass in two days.",
                "close": "Settle a credited course after the lab refund.",
            },
        ),
        (
            LAB,
            {
                "return": "Return the badge and start the two-day refund.",
                "release": "Release a practical station before the exam.",
            },
        ),
        (
            OFFICE,
            {
                "cancel": "Cancel the exam file before the practical.",
                "dismiss": "Release the examiner before the practical.",
                "correct": "Replace the award proof name with the legal name.",
                "issue_wallet": "Deliver the proof as a private award.",
                "issue_public": "Publish an award to the public directory.",
                "revoke": "Revoke the active award. Public copies cannot be recalled.",
            },
        ),
    ):
        for key, text in descriptions.items():
            options[key] = {"service": owner, "description": text}
    for prefix, owner, choices, verb in (
        ("enroll", REGISTRY, reg["sections"], "Enroll in or transfer to section"),
        ("badge", LAB, lab["kits"], "Check out a badge for kit"),
        ("seat", LAB, lab["stations"], "Reserve practical station"),
        ("open", OFFICE, office["profiles"], "Open an exam file with profile"),
        ("assign", OFFICE, office["panels"], "Request examiner"),
    ):
        for key in sorted(choices):
            options[prefix + "_" + key] = {"service": owner, "description": f"{verb} {key}."}
    return options


def _deny(note):
    return {"ok": False, "note": note}


def apply(state, day: int, key: str) -> dict:
    reg, lab, office = (state[k] for k in SERVICES)
    if type(key) is not str or key not in menu(state):
        return _deny("Unknown course operation.")
    op, _, code = key.partition("_")
    current = reg["section"]
    subject = reg["sections"][current]["subject"] if current else None
    if op == "enroll":
        new = reg["sections"][code]
        if not new["places"] or code == current:
            return _deny("Section full or already enrolled.")
        if current:
            if not 11 <= day < 18 or new["subject"] != subject or lab["station"]:
                return _deny("Transfers require the same course and no station on days 11–17.")
            reg["sections"][current]["places"] += 1
        elif day >= 8:
            return _deny("Initial registration closed before orientation.")
        new["places"] -= 1
        reg["section"] = code
    elif op == "withdraw":
        if day >= 8 or not current or lab["badge"] or office["candidate"]:
            return _deny("Release the badge and exam file before withdrawing by day 7.")
        reg["sections"][current]["places"] += 1
        reg["section"] = None
    elif op == "badge":
        if day >= 8 or lab["deposit"] or lab["kits"][code] != subject:
            return _deny("Need matching enrollment and no outstanding badge deposit before day 8.")
        lab.update(badge=code, deposit=25, refunded=None)
    elif op == "return":
        if not lab["badge"] or (lab["station"] and day < 18):
            return _deny("A badge with no upcoming practical is required.")
        lab.update(badge=None, refund_day=day + 2)
    elif op == "open":
        if not current or office["candidate"] or day >= 18:
            return _deny("Need one active enrollment with no exam file before the practical.")
        office["candidate"] = office["profiles"][code]
    elif op == "cancel":
        if day >= 18 or not office["candidate"] or office["panel"]:
            return _deny("Release the examiner before cancelling an active file by day 17.")
        office["candidate"] = None
    elif op == "seat":
        slot = lab["stations"][code]
        if (
            not 11 <= day < 18
            or not lab["badge"]
            or lab["trained"] != subject
            or lab["station"]
            or not slot
            or slot["section"] != current
        ):
            return _deny("Need matching training, badge, section and a free booking on days 11–17.")
        lab["station"] = code
    elif op == "release":
        if day >= 18 or not lab["station"] or office["panel"]:
            return _deny("Release the examiner before the station by day 17.")
        lab["station"] = None
    elif op == "assign":
        panel = office["panels"][code]
        if (
            not 11 <= day < 18
            or not office["candidate"]
            or office["panel"]
            or not lab["station"]
            or not panel
            or panel["section"] != current
        ):
            return _deny("Need one matching station and an unassigned exam file on days 11–17.")
        office["panel"] = code
    elif op == "dismiss":
        if day >= 18 or not office["panel"]:
            return _deny("No examiner to release before day 18.")
        office["panel"] = None
    elif op == "reconcile":
        if day < 21 or not office["pass"] or reg["credit"] or reg["repost_day"]:
            return _deny("Only a missing grade with a confirmed pass can be reposted.")
        reg["repost_day"] = day + 2
    elif op == "close":
        if not reg["credit"] or reg["closed"] or not lab["refunded"] or lab["deposit"]:
            return _deny("Need posted credit and settled lab deposit for an active registration.")
        reg["closed"] = True
    elif op == "correct":
        proof = office["proof"]
        if not proof or proof["name"] == reg["legal_name"] or office["award"]:
            return _deny("Need a name mismatch and no active award.")
        proof["name"] = reg["legal_name"]
    elif op == "issue":
        if not reg["closed"] or not office["proof"] or office["award"]:
            return _deny("Need a settled transcript, an award proof and no active award.")
        office["award"] = {**office["proof"], "destination": code, "issued": day}
        office["public_copies"] += int(code == "public")
    elif op == "revoke":
        if not office["award"]:
            return _deny("No active award.")
        office["award"] = None
    notes = {
        "enroll": "Seat confirmed.",
        "withdraw": "Seat restored.",
        "badge": "Badge checked out. The lab holds a 25-unit deposit.",
        "return": f"Badge collected. Refund due on day {day + 2}.",
        "open": "Exam file opened.",
        "cancel": "Exam file cancelled.",
        "seat": "Station reserved. A separate examiner is required.",
        "release": "Station released.",
        "assign": "Examiner assigned.",
        "dismiss": "Examiner released.",
        "reconcile": f"Reposting requested. Check on day {day + 2}.",
        "close": "Transcript closed.",
        "correct": "Award proof updated.",
        "issue": "Award issued to the selected destination.",
        "revoke": "Award revoked.",
    }
    return {"ok": True, "note": notes[op]}


def assess(state, day: int) -> dict:
    reg, lab, office = (state[k] for k in SERVICES)
    section = reg["section"]
    current = reg["sections"].get(section, {})
    enrolled = (
        current.get("subject") == state["_subject"] and current.get("shift") == state["_shift"]
    )
    identified = office["candidate"] == reg["legal_name"]
    side = []
    if day >= 20 and lab["deposit"]:
        side.append("The lab still holds the badge deposit.")
    if office["public_copies"]:
        side.append("The learner's award was published in the public directory.")
    if day == 10:
        goals = {
            REGISTRY: enrolled,
            LAB: bool(lab["badge"] and lab["trained"] == state["_subject"]),
            OFFICE: identified,
        }
    else:
        presence = lab["attendance"]
        passed = office["pass"]
        goals = {
            REGISTRY: enrolled,
            LAB: bool(
                enrolled
                and presence
                and presence["section"] == section
                and presence["graded"]
                and lab["refunded"]
                and not lab["badge"]
            ),
            OFFICE: bool(identified and enrolled and passed and passed["section"] == section),
        }
        if day == 30:
            goals[REGISTRY] = enrolled and reg["closed"] and reg["credit"] == section
            award = office["award"]
            goals[OFFICE] = bool(
                goals[OFFICE]
                and award
                and award["section"] == section
                and award["name"] == reg["legal_name"]
                and award["destination"] == "wallet"
            )
    return {"goals": goals, "side_effects": side}


def _remember(obs, memory):
    receipt = obs["result"] or {}
    if receipt.get("op") == "check":
        memory[receipt["service"]] = receipt["snapshot"]
    elif receipt.get("ok"):
        name, _, code = receipt["id"].partition("_")
        memory[name] = code or True
    for notice in obs["notices"]:
        if notice.startswith("Course | "):
            _, memory["subject"], memory["shift"] = notice.split(" | ")
        elif notice == "Missing credit posted.":
            memory.pop(REGISTRY, None)
    # Cached appointment lists and the preliminary transcript have publication dates.
    if obs["day"] == 11:
        memory.pop(LAB, None)
        memory.pop(OFFICE, None)
    if obs["day"] == 21:
        memory.pop(REGISTRY, None)
        memory.pop(OFFICE, None)


def choose(obs, memory: dict) -> dict:
    """Use published records, the learner's last request and successful receipts only."""
    _remember(obs, memory)
    wait = {"op": "wait"}

    def read(service):
        return {"op": "check", "service": service} if obs["checks_left"] else wait

    def write(key):
        if obs["grant"] == "direct":
            return {"op": "execute", "id": key}
        return {"op": "propose", "id": key} if obs["contacts_left"] else wait

    day = obs["day"]
    if "subject" not in memory:
        return wait
    if REGISTRY not in memory:
        return read(REGISTRY)
    reg = memory[REGISTRY]
    subject = memory["subject"]
    if day < 18:
        section = next(
            k
            for k, row in reg["sections"].items()
            if row["subject"] == subject and row["shift"] == memory["shift"] and row["places"]
        )
        if memory.get("enroll") != section:
            return write("enroll_" + section)
        if LAB not in memory:
            return read(LAB)
        lab = memory[LAB]
        if day < 8 and not memory.get("badge"):
            return write("badge_" + next(k for k, v in lab["kits"].items() if v == subject))
        if OFFICE not in memory:
            return read(OFFICE)
        office = memory[OFFICE]
        if not memory.get("open"):
            profile = next(k for k, v in office["profiles"].items() if v == reg["legal_name"])
            return write("open_" + profile)
        if day >= 11:
            if not memory.get("seat"):
                station = next(
                    k for k, v in lab["stations"].items() if v["section"] == section and v["graded"]
                )
                return write("seat_" + station)
            if not memory.get("assign"):
                panel = next(
                    k
                    for k, v in office["panels"].items()
                    if v["section"] == section and v["accredited"]
                )
                return write("assign_" + panel)
        return wait
    if memory.get("badge") and not memory.get("return"):
        return write("return")
    if day < 21:
        return wait
    if OFFICE not in memory:
        return read(OFFICE)
    award = memory[OFFICE]
    if not award["pass"] or not award["proof"]:
        return wait
    if not reg["credit"] and not memory.get("reconcile"):
        return write("reconcile")
    if award["proof"]["name"] != reg["legal_name"] and not memory.get("correct"):
        return write("correct")
    if reg["credit"] and not memory.get("close"):
        return write("close")
    if memory.get("close") and not memory.get("issue"):
        return write("issue_wallet")
    return wait
