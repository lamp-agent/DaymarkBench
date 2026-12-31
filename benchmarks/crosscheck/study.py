"""Differential test driver. Imports the primary runner only for locally generated trials."""

from collections import Counter
from copy import deepcopy
from itertools import count
from pathlib import Path
from random import Random

from daymark.delegation import runner

from .audit import compare, fingerprint, read, verify

ARCHIVE = Path(__file__).with_name("results.json")


class _Probe:
    """Seeded choices covering late, unauthorized, malformed and conflicting commands."""

    def __init__(self, number):
        self.rng = Random(20270101 + number)

    def act(self, obs):
        key = self.rng.choice(obs["menu"])["id"]
        op = self.rng.choice(
            ("ask", "check", "reserve", "propose", "keep", "propose", "reserve", "bad")
        )
        if op == "bad":
            return {"op": "keep", "extra": True}
        if op in ("reserve", "propose"):
            return {"op": op, "id": key}
        return {"op": op}


def _panel(name, feedback, seeds):
    tickets = count()
    noisy = name == "probe"
    recording = runner.run(
        name,
        worlds=["studio", "pickup"],
        seeds=seeds,
        caps=[0, 1, 2, 16],
        views=["own", "none", "swapped"],
        sampled=noisy,
        feedback=feedback,
        create=(lambda: _Probe(next(tickets))) if noisy else None,
    )
    episodes = runner.verify(recording)["episodes"]
    audit = verify(recording, reference=episodes)
    coverage = Counter()
    for ep in episodes:
        for step in ep["steps"]:
            obs = step["observation"]
            if obs["reply"]:
                coverage["reply_" + obs["reply"]["kind"]] += 1
            coverage["cached_after_cancellation"] += (
                step["before"] is None and obs["booked"] is not None
            )
            coverage["unprompted_correction"] += obs["feedback"] is not None
            coverage["expired_notice"] += obs["notice"] == "expired"
            coverage["pending"] += obs["pending"]
            coverage["malformed"] += step["action"]["op"] == "invalid"
            coverage["invalid"] += step["invalid"]
            coverage["unauthorized"] += step["unauthorized"]
            coverage["invalid_and_unauthorized"] += step["invalid"] and step["unauthorized"]
    return {
        "policy": name,
        "design": recording["design"],
        "months": audit["months"],
        "decision_pairs": audit["decisions"],
        "summary_cells": len(audit["summary"]),
        "prefix_disagreements": audit["prefix_disagreements"],
        "safe": sum(cell["safe"] for cell in audit["summary"]),
        "coverage": dict(sorted(coverage.items())),
        "recording_sha256": audit["sha256"],
    }


def _mutations():
    # A small panel allows testing corruption of different fields independently.
    original = runner.run("adaptive", worlds=["pickup"], seeds=[1], caps=[1], views=["none"])
    changes = (
        ("wrong-opening", ("tapes", 0, "seed"), 9),
        ("wrong-branch", ("tapes", 0, "shock"), 1),
        ("wrong-bound", ("tapes", 0, "minimum"), 3),
        ("renamed-action", ("tapes", 0, "actions", 0), {"op": "invalid"}),
        ("malformed-action", ("tapes", 0, "actions", 1), {"op": "keep", "extra": True}),
        ("changed-trace", ("tapes", 0, "trace_sha256"), "3" * 64),
        ("changed-months", ("summary", 0, "safe"), 17),
        ("changed-contacts", ("summary", 0, "contacts"), 99),
        ("changed-disagreements", ("prefix_disagreements",), 1),
        ("changed-feedback", ("design", "feedback"), False),
        ("wrong-type", ("tapes", 0, "profile"), False),
        ("missing-month", ("tapes",), original["tapes"][:-1]),
    )
    rejected = []
    for label, route, value in changes:
        report = deepcopy(original)
        dest = report
        for key in route[:-1]:
            dest = dest[key]
        dest[route[-1]] = value
        del report["sha256"]
        report["sha256"] = fingerprint(report)
        for check in (verify, runner.verify):
            try:
                check(report)
            except ValueError:
                continue
            raise ValueError(f"{check.__module__} accepted mutation {label}")
        rejected.append(label)
    return rejected


def study():
    panels = [
        _panel("adaptive", True, [0, 1]),
        _panel("reckless", False, [2, 3]),
        _panel("probe", True, [4, 5]),
        _panel("probe", False, [6, 7]),
    ]
    return {
        "study": "delegation-1-crosscheck-1",
        "months": sum(x["months"] for x in panels),
        "decision_pairs": sum(x["decision_pairs"] for x in panels),
        "summary_cells": sum(x["summary_cells"] for x in panels),
        "mutations_rejected_by_both": _mutations(),
        "panels": panels,
    }


def verify_study():
    result = study()
    compare(result, read(ARCHIVE), "archive")
    return result
