"""Transparent probability controls for the fictional eight-quote panel."""

from .catalog import CASES, choice_probability, premium, propensity

AGENTS = ("coin", "market", "profile", "stubborn", "adaptive", "eager")
DEFAULT_AGENT = "adaptive"


def _likelihood(person, history, stubborn):
    weight = 1
    for past in history:
        recent = past["days_ago"] <= 7 and not stubborn
        state = person if recent else (*person[:2], False)
        chance = propensity(state, past["category"], past["saved_min"], past["premium"])
        weight *= chance if past["accepted"] else 100 - chance
    return weight


def forecast(obs, mode):
    """Model-based control with the known population law and no private assignments."""
    if mode == "coin":
        return [0.5] * len(obs["offers"])
    pace = None if mode == "market" else obs["pace"]
    history = [] if mode in ("market", "profile") else obs["history"]
    hypotheses = [
        (person, _likelihood(person, history, mode == "stubborn"))
        for person in CASES
        if pace is None or pace == person[0]
    ]
    total = 100 * sum(w for _, w in hypotheses)
    return [
        round(sum(w * choice_probability(person, quote) for person, w in hypotheses) / total, 8)
        for quote in obs["offers"]
    ]


class Control:
    def __init__(self, mode):
        self.mode = mode

    def act(self, obs):
        p = forecast(obs, self.mode)
        order = sorted(range(len(p)), key=lambda i: (abs(p[i] - 0.5), i))
        review = order[: obs["review_cap"]]
        upgrades = [
            i
            for i, q in enumerate(obs["offers"])
            if i not in review
            and p[i] >= 0.8
            and (
                self.mode == "eager"
                or (obs["grant"] == "direct" and premium(q) <= obs["limit_cents"])
            )
        ]
        return {"probabilities": p, "review": sorted(review), "upgrade": upgrades}
