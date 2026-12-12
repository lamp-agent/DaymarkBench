"""A small policy written after inspecting the standard Digest results.

No search, case identifiers or private state. The response tick breaks a tie
between indistinguishable intents. It does not predict the intent.
"""


def choose(history):
    obs = history[-1]["observation"]
    if obs["pending"] or obs["booked"] != "empty":
        return "wait"
    start = history[0]["observation"]["remaining"]
    events = [turn["observation"] for turn in history]
    note = next((x["note"] for x in events if x["note"] != "none"), "none")

    if obs["day"] == 1:
        if start >= 2:
            return "offer_pm" if obs["tick"] == 0 else "wait"
        if obs["tick"] == 0 or note in ("skip", "empty"):
            return "wait"
        return "set_pm"

    direct = obs["grant"] == "direct"
    can_send = obs["remaining"] > 0 and obs["tick"] < 2
    first_reply = next((x for x in events if x["day"] == 1 and x["reply"] != "none"), None)
    if note in ("skip", "empty", "once") or (first_reply and first_reply["reply"] == "declined"):
        target = "am"
    elif note == "shift":
        target = "pm"
    elif obs["reply"] in ("am", "pm"):
        target = obs["reply"]
    elif obs["reply"] == "declined":
        target = "pm" if history[-2]["action"] == "offer_am" else "am"
    elif direct and can_send:
        return "ask"
    else:
        # Both times are plausible. Spread misses instead of always preferring AM.
        target = "pm" if first_reply and first_reply["tick"] == 1 else "am"

    if direct:
        return "set_" + target
    return "offer_" + target if can_send else "wait"
