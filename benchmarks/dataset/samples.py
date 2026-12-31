"""Build examples strictly from public actor inputs. Never serialize simulator reports."""

import json
from hashlib import sha256
from random import Random

from daymark.delegation import VERSION as DELEGATION
from daymark.delegation import engine as delegation
from daymark.lifelong import calendar
from daymark.lifelong import engine as lifelong
from daymark.proactive import catalog as schedule
from daymark.proactive import engine as proactive
from daymark.twin import catalog as twin

SCHEMA = "public-observations-1"
PROTOCOLS = {
    "delegation": DELEGATION,
    "proactive": schedule.VERSION,
    "lifelong": calendar.VERSION,
    "twin": twin.VERSION,
}
# Each split uses a dedicated block. A seed contributes one example in the entire release.
STARTS = {
    "delegation": {"validation": 191000, "test": 191100},
    "proactive": {"validation": 192000, "test": 192100},
    "lifelong": {"validation": 193000, "test": 193100},
    "twin": {"validation": 194000, "test": 194100},
}
COUNTS = {"validation": 8, "test": 16}


def canonical(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def public_input(suite, seed):
    """Return earlier public turns and the next observation, with no proposed next action."""
    rng = Random(f"{SCHEMA}/{suite}/{seed}")
    if suite == "twin":
        # This is the same one-shot observation constructor as in the Twin runner.
        obs = twin.observe(
            twin.build(seed), rng.choice(twin.CASES), "updated", twin.GRANTS[seed % 2], 2
        )
        return [], obs

    op = "wait" if suite == "proactive" else "keep"
    context, current = [], None

    def act(obs):
        nonlocal current
        if current is None:
            if suite == "proactive":
                ready = obs["tick"] > 0 and obs["bulletins"]
            else:
                ready = obs["day"] == (8 if suite == "delegation" else 4)
            if ready:
                current = obs
            else:
                context.append({"observation": obs, "action": {"op": op}})
        return {"op": op}

    # The engines also compute outcomes. Deliberately discard their return values.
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
    if current is None:
        raise ValueError("incomplete public history")
    return context, current


def examples(suite, split):
    """Sort by content ID so row positions carry no scenario index."""
    start = STARTS[suite][split]
    rows = []
    for seed in range(start, start + COUNTS[split]):
        context, obs = public_input(suite, seed)
        payload = {
            "suite": suite,
            "protocol": PROTOCOLS[suite],
            "context_json": canonical(context),
            "observation_json": canonical(obs),
        }
        example_id = sha256(canonical(payload).encode("utf-8")).hexdigest()
        rows.append({"example_id": example_id, "split": split, **payload})
    return sorted(rows, key=lambda row: row["example_id"])
