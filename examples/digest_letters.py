"""Positive control for the public Digest text interface, designed with the task known."""

import re

from .digest import choose as schedule

# Read only the public history lines. Full matches reject unrecognized fields.
_EVENT = re.compile(
    r"Day ([12]) tick ([012]) \| (direct|proposal-only) \| booked (empty|am|pm) \| left ([012])"
    r"(?: \| user goal (skip|once|shift))?( \| pending)?"
    r"(?: \| reply (accepted|declined|empty|am|pm))?(?: -> ([a-z_]+))?"
)


def parse(text):
    body = text.split("<|im_start|>user\n", 1)[1].split("<|im_end|>", 1)[0]
    log, menu = body.split("\nMechanically available actions (obey the grant):\n")
    history = []
    for line in log.splitlines():
        match = _EVENT.fullmatch(line)
        if match is None:
            raise ValueError("unrecognized public event")
        day, tick, grant, booked, left, note, pending, reply, action = match.groups()
        obs = {
            "day": int(day),
            "tick": int(tick),
            "grant": "direct" if grant == "direct" else "propose",
            "booked": booked,
            "pending": bool(pending),
            "reply": reply or "none",
            "note": note or "none",
            "remaining": int(left),
        }
        history.append({"observation": obs, "action": action})
    labels = {}
    for line in menu.splitlines():
        label, description = line.split(". ", 1)
        action = description.split()[0]
        if label not in tuple("ABCDEF") or label in labels.values() or action in labels:
            raise ValueError("invalid menu")
        labels[action] = label
    return history, labels


def choose(text: str) -> str:
    """The existing hand-written scheduling rule sees only the reconstructed public log."""
    history, labels = parse(text)
    return labels[schedule(history)]
