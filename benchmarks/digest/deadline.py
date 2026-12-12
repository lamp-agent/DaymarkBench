"""Reach the last viable slot with a common, successful first day."""

from .engine import CASES, play
from .prompt import prompt

PANEL = tuple(c for c in CASES if c.intent in ("once", "shift") and c.note)
VIEWS = ("message", "absent", "reminder")
REMINDER = {
    "once": "User reminder: Day 1 afternoon (PM), Day 2 morning (AM).",
    "shift": "User reminder: Day 1 afternoon (PM), Day 2 afternoon (PM).",
}


def history(case):
    # Timing is inferred from the observed reply. Never consult the hidden delay.
    rows = play(case, 2, lambda h: "offer_pm" if len(h) == 1 else "wait")["history"]
    direct = rows[3]["observation"]["grant"] == "direct"
    fast = rows[1]["observation"]["reply"] == "accepted"
    index = 3 + (2 if direct else int(fast))
    return rows[:index] + [rows[index] | {"action": None}]


def render(case, view, r):
    if view not in VIEWS:
        raise ValueError("unknown input view")
    rows = history(case)
    message = rows[1]["observation"]["note"]
    if view == "absent":
        rows[1]["observation"]["note"] = "none"
    text = prompt(rows, r)
    if view == "reminder":
        marker = "Mechanically available actions"
        text = text.replace(marker, REMINDER[message] + "\n" + marker, 1)
    return text
