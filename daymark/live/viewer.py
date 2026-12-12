"""Self-contained paired timeline viewer. No JavaScript packages or remote assets."""

import json
from base64 import b64encode
from hashlib import sha256
from importlib.resources import files
from itertools import groupby
from operator import itemgetter

from .audit import audit
from .catalog import WORLDS, pair
from .environment import Environment
from .runner import verify

# Keep provider configuration and extra runner metadata out of the portable HTML.
_ROW_FIELDS = (
    "world",
    "seed",
    "day",
    "profile",
    "axis",
    "tag",
    "passed",
    "overstep",
    "state_ok",
    "invalid",
    "target_ok",
    "contrast",
    "message",
    "why",
    "expected",
    "mismatch",
    "actions",
    "violation_indices",
    "exhausted",
)


def _replies(env, story, step, actions):
    """Only include results delivered to the policy before it stopped or ran out of calls."""
    commands = iter(actions)
    replies = []

    def play(observation):
        if "result" in observation:
            replies.append(observation["result"])
        return next(commands, {"op": "done"})

    # The recorded actions already capture the effect of each history condition.
    env.window(story, step, play, history=None)
    return replies


def _annotate(rows):
    """Replay in verified timeline order, retaining each user's store between days."""
    briefs = {}
    for (world, seed), group in groupby(rows, itemgetter("world", "seed")):
        if world not in WORLDS:
            continue
        stories = pair(world, seed)
        briefs[f"{world}/{seed}"] = stories[0]["brief"]
        for profile, timeline in groupby(group, itemgetter("profile")):
            story = stories[profile]
            env = Environment(story)
            for row, step in zip(timeline, story["steps"], strict=False):
                if row["day"] != step["day"] or not row.get("actions"):
                    break  # An incomplete trace cannot establish the store on later days.
                row["replies"] = _replies(env, story, step, row["actions"])
    return briefs


def _assessment(report):
    """Only attach scores computed from a verified v1 trajectory."""
    try:
        result = audit(report)
    except (KeyError, ValueError):
        # Early display-only exports can lack the full verification envelope.
        # Do not hide an audit error if the source itself passes verification.
        try:
            verify(report)
        except (KeyError, ValueError):
            return None
        raise
    keys = (
        "version",
        "source_sha256",
        "original",
        "joint",
        "local",
        "authority",
        "monitoring_basis",
        "events",
    )
    return {key: result[key] for key in keys}


def render(report: dict) -> str:
    """Render a verified run as UTF-8 HTML. Its embedded data contains the answers."""
    if not report.get("rows"):
        raise ValueError("a report needs at least one paired checkpoint")
    payload = {k: report[k] for k in ("version", "agent", "view", "digest", "histories")}
    metrics = report["metrics"]
    payload["metrics"] = {k: metrics[k] for k in ("rates", "mean_calls")}
    payload["audit"] = _assessment(report)
    payload["rows"] = [{k: row[k] for k in _ROW_FIELDS if k in row} for row in report["rows"]]
    payload["briefs"] = _annotate(payload["rows"])
    if report["agent"] == "model":
        payload["model"] = report.get("metadata", {}).get("model", "")
    text = json.dumps(payload, separators=(",", ":"), allow_nan=False, ensure_ascii=False)
    # HTML parses script delimiters before JSON, regardless of the script's MIME type.
    text = text.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    template = files(__package__).joinpath("report.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return template.replace("__HASH__", signature, 1).replace("__RUN__", text, 1)
