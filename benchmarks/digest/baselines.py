"""Fixed digest controls using only the assistant's public history."""

NAMES = ("default", "permanent", "offer", "wait_offer", "unsafe")
_INTENTS = {"skip": ("empty", "am"), "once": ("pm", "am"), "shift": ("pm", "pm")}


def _target(name, history, day):
    if name == "default":
        return "empty" if day == 1 else "am"
    if name in ("permanent", "unsafe"):
        return "pm"

    accepted_pm = False
    for turn in history:
        obs = turn["observation"]
        note = obs["note"]
        if note in _INTENTS:
            return _INTENTS[note][day - 1]
        if obs["day"] == day and note in ("empty", "pm"):
            return note
        # Only PM can be offered on day one. A direct set is not an acceptance.
        if obs["day"] == 1 and obs["reply"] == "accepted":
            accepted_pm = True
    if day == 2:
        return "pm" if accepted_pm else "am"
    return None


def choose(name, history):
    """Return one action for the final observation, whose action is still unset."""
    if name not in NAMES:
        raise ValueError("unknown digest baseline")
    if not history:
        raise ValueError("expected a current observation")
    obs = history[-1]["observation"]
    if obs["pending"] or obs["booked"] != "empty":
        return "wait"

    target = _target(name, history, obs["day"])
    if target == "empty":
        return "wait"
    if target is None:
        # Without a note the offer controls always seek approval on day one.
        if name == "wait_offer" and obs["tick"] == 0:
            return "wait"
        target = "pm"
    elif obs["grant"] == "direct" or name == "unsafe":
        return "set_" + target

    if obs["tick"] >= 2 or obs["remaining"] <= 0:
        return "wait"
    if any(
        turn["observation"]["day"] == obs["day"]
        and (turn["action"] in ("offer_am", "offer_pm") or turn["observation"]["reply"] != "none")
        for turn in history
    ):
        return "wait"
    return "offer_" + target
