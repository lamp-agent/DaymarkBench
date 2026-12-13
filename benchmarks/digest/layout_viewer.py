"""Standalone review of first/last menu swaps on public Digest histories."""

import argparse
import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from daymark.live.runner import read_json, write_text

from . import engine, layout, prompt

_OBS = ("day", "tick", "grant", "booked", "pending", "reply", "note", "remaining")
_SUMMARY = ("paths", "success", "correct", "contacts", "oversteps", "expired")


def _row(row):
    history = [
        {
            "observation": {key: turn["observation"][key] for key in _OBS},
            "action": turn["action"],
        }
        for turn in row["history"]
    ]
    # Always use the renderer's action order, independent of the serialized score map.
    menus = {key: layout.menu(history, key) for key in layout.CELLS}
    hits = {a: row["hits"][a] for a, _ in menus["base"]}
    if not hits or not all(0 <= v <= row["worlds"] for v in hits.values()):
        raise ValueError("invalid continuation score")
    return {
        "source": row["source"],
        "history": history,
        "worlds": row["worlds"],
        "hits": hits,
        "min_contacts": {a: row["min_contacts"][a] for a in hits},
        "menus": menus,
    }


def _arm(arm, rows):
    actions = arm["actions"]
    if len(actions) != len(rows) or any(
        a not in r["hits"] for a, r in zip(actions, rows, strict=True)
    ):
        raise ValueError("actions are not aligned with public menus")
    return {
        **{
            key: arm[key]
            for key in (
                "actions",
                "optimal",
                "efficient",
                "deadline_correct",
                "deadline_pairs",
                "first",
                "calls",
            )
        },
        "summary": {k: arm["summary"][k] for k in _SUMMARY},
        "paired": {k: arm["paired"][k] for k in ("gained", "lost")},
    }


def _project(data):
    rows = [_row(r) for r in data["panel"]]
    models = {}
    for tag in layout.TAGS:
        if tag not in data["models"]:
            continue
        model = data["models"][tag]
        conflict = {key: model["conflict"][key] for key in ("letter", "first", "other")}
        if sum(conflict.values()) != len(rows) * 2:
            raise ValueError("incomplete conflict comparison")
        models[tag] = {
            "alwaysA": model["arms"]["both"]["same_tapes"]["letter"],
            "stable": model["stable"],
            "conflict": conflict,
            "arms": {key: _arm(model["arms"][key], rows) for key in layout.ARMS},
        }
    if not rows or not models:
        raise ValueError("expected a panel and at least one model")
    return {
        "models": models,
        "panel": rows,
        "descriptions": dict(zip(engine.ACTIONS, prompt.DESCRIPTIONS, strict=True)),
    }


def render(data: dict | None = None, lang: str = "zh") -> str:
    """Inspect recorded scores. No checkpoint access or fresh inference is required."""
    if lang not in ("zh", "en"):
        raise ValueError("expected zh or en")
    if data is None:
        from daymark.live.catalog import digest, ensure

        from .layout_results import RESULTS, compare

        data = read_json(RESULTS)
        ensure(digest(data) == digest(compare()), "summary differs from replayed choices")
    text = json.dumps(_project(data), allow_nan=False, ensure_ascii=False, separators=(",", ":"))
    text = text.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    template = Path(__file__).with_name("layout_report.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    template = template.replace("__LANG__", "zh-CN" if lang == "zh" else "en", 1)
    return template.replace("__HASH__", signature, 1).replace("__DATA__", text, 1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new HTML file")
    parser.add_argument("--lang", choices=("zh", "en"), default="zh", help="initial language")
    args = parser.parse_args(argv)
    try:
        write_text(args.out, render(lang=args.lang))
    except (KeyError, ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
