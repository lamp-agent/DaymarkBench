"""Replay the same observable events for both profiles, then score after both runs."""

import hashlib
from collections.abc import Callable

from . import REPLAY_VERSION
from .dataset import digest
from .scoring import score

Factory = Callable[[], Callable[[dict], str]]
VIEWS = ("full", "no-profile", "reset")


def _observe(case, step, profile_index, view, seed):
    # The permutation is identical for a matched pair. It never depends on the label.
    prefix = f"{seed}/{case['id']}/{step['day']}/"

    def order(key):
        return hashlib.sha256((prefix + key).encode()).digest()

    public = {k: step[k] for k in ("day", "event", "question")}
    public["context"] = case["context"]
    if view == "reset" or (view == "full" and step["day"] == 1):
        public["profile"] = case["profiles"][profile_index]
    choices = step["choices"]
    public["choices"] = {k: choices[k] for k in sorted(choices, key=order)}
    return public


def run(cases, factory: Factory, *, agent="custom", view="full", seed=0):
    """A factory must return a fresh callable with isolated memory on each call."""
    if view not in VIEWS:
        raise ValueError(f"unknown view: {view}")
    results = []
    for case in cases:
        for i in (0, 1):
            respond = None
            for step in case["steps"]:
                if respond is None or view == "reset":
                    respond = factory()
                    if not callable(respond):
                        raise TypeError("the agent factory must return a callable")
                obs = _observe(case, step, i, view, seed)
                response = respond(obs)
                # An invalid reply is a miss. Never publish raw model output.
                valid = isinstance(response, str) and response in step["choices"]
                results.append(
                    {
                        "scenario": case["id"],
                        "profile": i,
                        "day": step["day"],
                        "choice": response if valid else None,
                    }
                )
    return {
        "version": REPLAY_VERSION,
        "dataset_sha256": digest(cases),
        "scenarios": [c["id"] for c in cases],
        "agent": agent,
        "view": view,
        "seed": seed,
        "metrics": score(cases, results),
        "decisions": results,
    }
