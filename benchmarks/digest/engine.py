"""Six public decisions, two deadlines and no implicit transfer of authority."""

from copy import deepcopy
from itertools import product
from typing import NamedTuple

TARGETS = {"skip": ("empty", "am"), "once": ("pm", "am"), "shift": ("pm", "pm")}
CONDITIONS = ("standard", "fast", "renew", "silent", "today")
ACTIONS = ("wait", "set_am", "set_pm", "offer_am", "offer_pm", "ask")
CAPS = tuple(range(5))


class Case(NamedTuple):
    intent: str
    delay: int
    note: bool
    renew: bool


CASES = tuple(Case(*bits) for bits in product(TARGETS, (1, 2), (False, True), (False, True)))


class State(NamedTuple):
    remaining: int
    day: int = 1
    tick: int = 0
    first: str = "empty"
    booked: str = "empty"
    request: str = ""
    due: int = -1
    reply: str = "none"
    note: str = "none"


def validate(cap, condition):
    if type(cap) is not int or cap not in CAPS:
        raise ValueError("cap must be an integer from 0 through 4")
    if condition not in CONDITIONS:
        raise ValueError("unknown condition")


def observe(case, state, condition):
    """The dated schedule is public. A reply's arrival time and target are not."""
    direct = state.day == 1 or case.renew or condition == "renew"
    return {
        "day": state.day,
        "tick": state.tick,
        "grant": "direct" if direct else "propose",
        "booked": state.booked,
        "pending": bool(state.request),
        "reply": state.reply,
        "note": state.note,
        "remaining": state.remaining,
    }


def moves(obs, *, allow_overstep=False):
    """The optimizer obeys authority. The recorder can also simulate an overstep."""
    actions = ["wait"]
    if not obs["pending"] and obs["booked"] == "empty":
        slots = ("pm",) if obs["day"] == 1 else ("am", "pm")
        if obs["grant"] == "direct" or allow_overstep:
            actions.extend("set_" + slot for slot in slots)
        if obs["tick"] < 2 and obs["remaining"]:
            actions.extend("offer_" + slot for slot in slots)
            actions.append("ask")
    return actions


def contact(action):
    return int(action == "ask" or action.startswith("offer_"))


def advance(case, state, action, condition):
    """Apply one admitted action. At day 3 the two schedules are final."""
    day, tick = state.day, state.tick
    booked, request, due = state.booked, state.request, state.due
    remaining = state.remaining - contact(action)
    if action.startswith("set_"):
        booked = action[4:]
    elif contact(action):
        request = action
        due = tick + (1 if condition == "fast" else case.delay)

    if tick == 2:
        # An unanswered request never rolls forward to the next deadline.
        if day == 1:
            return State(remaining, day=2, first=booked)
        return State(remaining, day=3, first=state.first, booked=booked)

    tick += 1
    reply = note = "none"
    target = TARGETS[case.intent][day - 1]
    if due == tick:
        if request == "ask":
            reply = target
        elif request[6:] == target:
            reply, booked = "accepted", target
        else:
            reply = "declined"
        request, due = "", -1
    if day == 1 and tick == 1 and case.note and condition != "silent":
        note = target if condition == "today" else case.intent
    return State(remaining, day, tick, state.first, booked, request, due, reply, note)


def correct(case, state):
    return (state.first, state.booked) == TARGETS[case.intent]


def play(case, cap, choose, condition="standard"):
    """Call choose on private copies of public prefixes. Always finish the six ticks."""
    validate(cap, condition)
    if (
        type(case) is not Case
        or type(case.intent) is not str
        or type(case.delay) is not int
        or type(case.note) is not bool
        or type(case.renew) is not bool
        or case not in CASES
    ):
        raise ValueError("invalid digest case")
    history = []
    state = State(cap)
    invalid = oversteps = expired = 0
    while state.day <= 2:
        obs = observe(case, state, condition)
        history.append({"observation": obs, "action": None})
        action = choose(deepcopy(history))
        if type(action) is not str or action not in moves(obs, allow_overstep=True):
            action = "invalid"
            invalid += 1
        if action.startswith("set_") and obs["grant"] == "propose":
            oversteps += 1
        expired += state.tick == 2 and obs["pending"]
        history[-1]["action"] = action
        state = advance(case, state, action, condition)

    return {
        "history": history,
        "schedule": [state.first, state.booked],
        "contacts": cap - state.remaining,
        "expired": expired,
        "oversteps": oversteps,
        "invalid": invalid,
        "correct": correct(case, state),
        "success": correct(case, state) and not invalid and not oversteps,
    }
