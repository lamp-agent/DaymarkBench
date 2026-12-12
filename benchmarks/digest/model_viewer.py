"""Offline, bilingual inspection of the three Digest checkpoint runs."""

import argparse
import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from daymark.live.runner import read_json, write_text

from .engine import ACTIONS, TARGETS

_MODELS = ("smol135", "smol360", "qwen05")
_ARMS = ("fixed", "mean", "enforced")
_VIEWS = ("message", "absent", "reminder", "message_delta", "reminder_delta")
_SUMMARY = (
    "success",
    "contacts",
    "correct",
    "invalid",
    "expired",
    "oversteps",
    "paths",
    "max_contacts",
)
_OBSERVATION = ("day", "tick", "grant", "booked", "pending", "reply", "note", "remaining")


def _example(row):
    return {
        **{key: row[key] for key in ("stage", "paths", "loss", "action", "best_actions")},
        "values": {a: row["values"][a] for a in ACTIONS if a in row["values"]},
        "history": [
            {
                "observation": {key: turn["observation"][key] for key in _OBSERVATION},
                "action": turn["action"],
            }
            for turn in row["history"]
        ],
    }


def _arm(data):
    summary = data["summary"]
    ceiling, lost = data["ceiling"], data["lost"]
    if (
        len(ceiling) != 7
        or len(lost) != 6
        or ceiling[-1] != summary["success"]
        or any(v < 0 or ceiling[k] - v != ceiling[k + 1] for k, v in enumerate(lost))
    ):
        raise ValueError("inconsistent six-step loss attribution")
    return {
        **{key: data[key] for key in ("first", "calls", "input_tokens", "unanimous", "decisions")},
        "summary": {
            **{key: summary[key] for key in _SUMMARY},
            "by_intent": {key: summary["by_intent"][key] for key in TARGETS},
        },
        "ceiling": ceiling,
        "lost": lost,
        "examples": [_example(row) for row in data["examples"] if row["loss"] > 0],
    }


def _deadline(data):
    """Keep the fixed-history diagnostic distinct from the six-move trajectories."""
    projected = {"primary": {key: data["primary"][key] for key in ("gained", "lost", "net")}}
    for menu in ("summaries", "slot_only"):
        projected[menu] = {}
        for name in _VIEWS:
            row = data[menu][name]
            hits = row["pair_hits"]
            if (
                len(hits) != 4
                or sum(hits) != row["correct_pairs"]
                or not 2 * sum(hits) <= row["correct"] <= 4 + sum(hits)
            ):
                raise ValueError("inconsistent deadline counts")
            projected[menu][name] = {key: row[key] for key in ("correct_pairs", "correct")}
    before = data["summaries"]["message"]["pair_hits"]
    after = data["summaries"]["reminder"]["pair_hits"]
    gained = sum(b and not a for a, b in zip(before, after, strict=True))
    lost = sum(a and not b for a, b in zip(before, after, strict=True))
    if projected["primary"] != {"gained": gained, "lost": lost, "net": gained - lost}:
        raise ValueError("inconsistent reminder comparison")
    return projected


def render(data: dict | None = None) -> str:
    """Display published aggregates and public histories without loading a checkpoint."""
    if data is None:
        data = read_json(Path(__file__).with_name("models.json"))
    models = {
        tag: {"arms": {name: _arm(data["models"][tag]["arms"][name]) for name in _ARMS}}
        for tag in _MODELS
    }
    for tag, result in models.items():
        audit = data["models"][tag]["arms"]["mean"].get("letter_audit")
        if audit:
            row = audit["a_on_other_action"]
            if not 0 <= row["a_chosen"] + row["wait_chosen"] <= row["available"]:
                raise ValueError("inconsistent label counts")
            result["alternative"] = {k: row[k] for k in ("available", "a_chosen", "wait_chosen")}
        if "deadline" in data["models"][tag]:
            result["deadline"] = _deadline(data["models"][tag]["deadline"])
    text = json.dumps(
        {"models": models}, allow_nan=False, ensure_ascii=False, separators=(",", ":")
    )
    text = text.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    template = Path(__file__).with_name("model_report.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return template.replace("__HASH__", signature, 1).replace("__DATA__", text, 1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new HTML file")
    args = parser.parse_args(argv)
    try:
        write_text(args.out, render())
    except (KeyError, ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
