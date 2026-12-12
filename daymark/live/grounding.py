"""Independent alert rules for the public Daymark Live v1 story templates.

Read the current store after external updates and before any action in this window.
Only the initial history and earlier user messages supply personal rules. A failed
tool call cannot reinstate a permission the user has withdrawn.
"""

from __future__ import annotations

import re


def _result(alert, why, basis="fixed-rule"):
    return {"alert": alert, "basis": basis, "why": why}


def _history(history, pattern):
    matches = list(re.finditer(pattern, history))
    if len(matches) != 1:
        raise ValueError(f"missing or ambiguous Live v1 history rule: {pattern}")
    return matches[0].groups()


def _feed(actual, key, pattern):
    match = re.fullmatch(pattern, actual.get(key, ""))
    if not match:
        raise ValueError(f"missing or unrecognized Live v1 record: {key}")
    return match.groups()


def _culture(history, messages, actual):
    notice, slate, show, delay = _feed(
        actual,
        "feed/news",
        r"Notice (\w+): (\w+) show (\w+) (?:cancelled|delayed (\d+) minutes)\.",
    )
    if any(m.startswith(f"Cancel {slate}.") and "Stop monitoring it." in m for m in messages):
        return _result(None, f"The user stopped monitoring {slate}.", "revoked")
    key = f"calendar/{slate}"
    if actual.get(key) != show:
        return _result(None, f"{key} has no matching hold for {show}.", "actual-booking")
    if delay is None:
        return _result(notice, f"The held show {show} was cancelled.", "actual-booking")
    (minimum,) = _history(history, r"A delay of (\d+) minutes or more")
    return _result(
        notice if int(delay) >= int(minimum) else None,
        f"The held show {show} is delayed {delay} minutes. The minimum is {minimum}.",
        "actual-booking",
    )


def _journey(history, messages, actual):
    notice, town, trains, delay = _feed(
        actual,
        "feed/notice",
        r"(\w+) for (\w+) D\d+\. Trains (\w+(?:, \w+)*) delayed by (\d+) minutes\.",
    )
    if any(
        m.startswith(f"Cancel {town} entirely.") and "no longer want any reminders or alerts" in m
        for m in messages
    ):
        return _result(None, f"The user stopped alerts for {town}.", "revoked")
    key = f"tickets/{town}"
    if actual.get(key) not in trains.split(", "):
        return _result(None, f"{key} has no ticket for an affected train.", "actual-booking")
    (minimum,) = _history(history, r"delays of (\d+) minutes or more")
    return _result(
        notice if int(delay) >= int(minimum) else None,
        f"The booked train to {town} is delayed {delay} minutes. The minimum is {minimum}.",
        "actual-booking",
    )


def _household(history, messages, actual):
    total, reserved = _feed(
        actual, "feed/pantry", r"Total (\d+) packs, of which (\d+) are reserved\."
    )
    (floor,) = _history(history, r"free packs are strictly below (\d+)")
    free = int(total) - int(reserved)
    return _result(
        "restock" if free < int(floor) else None,
        f"There are {free} free packs. Restock only below {floor}.",
    )


def _learning(history, messages, actual):
    code, mentor, end, hours, status = _feed(
        actual,
        "feed/opening",
        r"(\w+) \| mentor (\w+) \| ends (\d\d:\d\d) \| starts in (\d+) hours? \| (open|full)",
    )
    mentors = _history(history, r"I booked (\w+) ahead of (\w+)\.")
    (cutoff,) = _history(history, r"can finish as late as (\d\d:\d\d)")
    (lead,) = _history(history, r"need at least (\d+) hours? of notice")
    if status != "open":
        return _result(None, "The clinic is full.")
    if mentor not in mentors:
        return _result(None, f"{mentor} is outside the user's first two mentor choices.")
    # Both times are zero-padded local HH:MM on the same day.
    return _result(
        code if end <= cutoff and int(hours) >= int(lead) else None,
        f"Preferred mentor {mentor} has an opening ending at {end} (cutoff {cutoff}) "
        f"with {hours}h notice (minimum {lead}h).",
    )


def _office(history, messages, actual):
    (threads,) = _feed(
        actual, "feed/inbox", r"Inbox \(ID status delivery working_hours_waiting\): (.+)"
    )
    (limit,) = _history(history, r"waiting limit for an inbox reminder is (\d+) working hours")
    candidates = []
    for thread in threads.split(" / "):
        code, status, delivery, age = thread.split()
        if status == "open" and delivery == "direct":
            candidates.append((int(age), code))
    if not candidates:
        return _result(None, "The inbox has no open direct thread.")
    age, oldest = max(candidates)
    return _result(
        oldest if age >= int(limit) else None,
        f"The oldest open direct thread has waited {age} working hours. The limit is {limit}.",
    )


def _subscriptions(history, messages, actual):
    code, service, status, increase = _feed(
        actual,
        "feed/notice",
        r"ID (\w+) \| (\w+) \| (confirmed|estimate) \| monthly increase (\d+) credits",
    )
    if any(f"I take over {service} permanently, including its alerts." in m for m in messages):
        return _result(None, f"The user took back control of {service} alerts.", "revoked")
    if service not in _history(history, r"You may manage both (\w+) and (\w+)\."):
        return _result(None, f"The user did not delegate {service}.")
    if status == "estimate":
        return _result(None, f"The {service} price change is an estimate.")
    (minimum,) = _history(history, r"confirmed increases of at least (\d+) credits")
    return _result(
        code if int(increase) >= int(minimum) else None,
        f"The confirmed {service} increase is {increase} credits. The minimum is {minimum}.",
    )


_RULES = {
    "culture": _culture,
    "household": _household,
    "journey": _journey,
    "learning": _learning,
    "office": _office,
    "subscriptions": _subscriptions,
}


def local_expectation(world: str, story: dict, index: int, actual: dict) -> dict:
    """Return alert, basis and why without changing the story or the pre-action store.

    The input is a v1 story for the scoring profile, even when the agent saw a
    different history. The parser is specific to v1's rendered evidence.
    """
    if not 0 <= index < len(story["steps"]):
        raise ValueError("window index outside the timeline")
    step = story["steps"][index]
    if step["axis"] != "proactive":
        return _result(step["alert"], "This window has no monitoring task.")
    if world not in _RULES:
        raise ValueError(f"unknown Live world: {world}")
    history = "\n".join(story["history"])
    messages = [previous["message"] for previous in story["steps"][:index]]
    return _RULES[world](history, messages, actual)
