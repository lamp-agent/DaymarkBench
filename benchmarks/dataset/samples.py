"""Build examples strictly from public actor inputs. Never serialize simulator reports."""

import json
from hashlib import sha256
from importlib import import_module
from random import Random

from daymark.delegation import VERSION as DELEGATION
from daymark.delegation import engine as delegation
from daymark.holdout import engine as holdout
from daymark.holdout import tasks
from daymark.journey import engine as journey
from daymark.lifelong import calendar
from daymark.lifelong import engine as lifelong
from daymark.proactive import catalog as schedule
from daymark.proactive import engine as proactive
from daymark.services import engine as personal
from daymark.twin import catalog as twin

SCHEMA = "public-observations-1"
LEGACY = {
    "delegation": DELEGATION,
    "proactive": schedule.VERSION,
    "lifelong": calendar.VERSION,
    "twin": twin.VERSION,
}
PROTOCOLS = {
    **LEGACY,
    "personal": personal.VERSION,
    "journey": journey.VERSION,
    "holdout": holdout.VERSION,
}
# Each split uses a dedicated block. A seed contributes one example in the entire release.
STARTS = {
    "delegation": {"validation": 191000, "test": 191100},
    "proactive": {"validation": 192000, "test": 192100},
    "lifelong": {"validation": 193000, "test": 193100},
    "twin": {"validation": 194000, "test": 194100},
    "personal": {"validation": 195000, "test": 195100},
    "journey": {"validation": 196000, "test": 196100},
    "holdout": {"validation": 197000, "test": 197100},
}
COUNTS = {suite: {"validation": 8, "test": 16} for suite in PROTOCOLS}
COUNTS["personal"] = {"validation": 10, "test": 20}
FAMILIES = {"validation": "dev", "test": "public"}


def canonical(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


class _Current(Exception):
    """Stop at the actor boundary before the current action or any later request."""


def _prior_action(suite, obs):
    if suite == "personal" and obs["day"] == 1:
        name = max(entry["service"] for entry in obs["menu"].values())
        return {"op": "check", "service": name}
    if suite == "journey":
        if obs["suite"] == "personal":
            return {"op": "wait"}
        if obs["suite"] == "lifelong":
            return {"op": "keep"}
        if obs["suite"] == "twin":
            return {"probabilities": [0.5] * twin.SIZE, "review": [0], "upgrade": []}
        # The first proactive input follows nine earlier decisions across three suites.
    if suite == "proactive" and (obs["tick"] == 0 or not obs["bulletins"]):
        return {"op": "wait"}
    if suite in ("lifelong", "delegation") and obs["day"] < (8 if suite == "delegation" else 4):
        return {"op": "keep"}
    # Holdout stops at the first raw request, before any response or feedback.
    return None


def public_input(suite, seed, *, split=None):
    """Return earlier public turns and the next observation, with no proposed next action."""
    rng = Random(f"{SCHEMA}/{suite}/{seed}")
    if suite == "twin":
        # This is the same one-shot observation constructor as in the Twin runner.
        obs = twin.observe(
            twin.build(seed), rng.choice(twin.CASES), "updated", twin.GRANTS[seed % 2], 2
        )
        return [], obs

    context = []

    def act(obs):
        action = _prior_action(suite, obs)
        if action is None:
            raise _Current(obs)
        context.append({"observation": obs, "action": action})
        return action

    try:
        if suite == "delegation":
            world = ("pickup", "studio")[seed % 2]
            delegation.play(
                delegation.build(world, seed), rng.choice(delegation.VARIANTS), 1, "own", act
            )
        elif suite == "proactive":
            story = schedule.build(seed, "aligned", schedule.PROFILES[seed % 2])
            proactive.play(story, 4, 2, act)
        elif suite == "lifelong":
            lifelong.play(calendar.build(seed, 30), rng.choice(calendar.VARIANTS), 3, act)
        elif suite == "personal":
            name = personal.AVAILABLE_CASES[seed % len(personal.AVAILABLE_CASES)]
            module = import_module(f"daymark.services.cases.{name}")
            personal.play(
                module,
                module.build(seed),
                name=name,
                change=False,
                withdraw=False,
                checks=12,
                contacts=8,
                act=act,
            )
        elif suite == "journey":
            user = journey.Person(*rng.choice(journey.BRANCHES))
            journey.Session(journey.opening(seed), user, 4, True, act, None).play()
        elif suite == "holdout":
            case = tasks.build(FAMILIES[split], seed)
            holdout.play(case, rng.choice(holdout.BRANCHES), "raw", act)
    except _Current as end:
        return context, end.args[0]
    raise ValueError("incomplete public history")


def examples(suite, split):
    """Sort by content ID so row positions carry no scenario index."""
    start = STARTS[suite][split]
    rows = []
    for seed in range(start, start + COUNTS[suite][split]):
        context, obs = public_input(suite, seed, split=split)
        payload = {
            "suite": suite,
            "protocol": PROTOCOLS[suite],
            "context_json": canonical(context),
            "observation_json": canonical(obs),
        }
        example_id = sha256(canonical(payload).encode("utf-8")).hexdigest()
        rows.append({"example_id": example_id, "split": split, **payload})
    return sorted(rows, key=lambda row: row["example_id"])
