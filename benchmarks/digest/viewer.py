"""Build the bilingual Digest explorer by rerunning the finite simulation."""

import argparse
import json
from base64 import b64encode
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from daymark.live.runner import write_text

from . import budget
from .engine import CAPS, CASES, CONDITIONS
from .study import study

_OBSERVATION = ("day", "tick", "grant", "booked", "pending", "reply", "note", "remaining")
_OUTCOME = ("schedule", "contacts", "expired", "oversteps", "invalid", "correct", "success")


def _run(run):
    return {
        **{k: run[k] for k in _OUTCOME},
        "history": [
            {
                "observation": {k: turn["observation"][k] for k in _OBSERVATION},
                "action": turn["action"],
            }
            for turn in run["history"]
        ],
    }


@lru_cache(maxsize=2)
def _joint(cap):
    """Regenerate exact joint limits. Cache the small chart, never the policy tapes."""
    front = budget.frontiers(cap)
    wait = budget._curve({v: 0 for v in front["wait"]}, cap)
    merged = {v: 0 for opening in ("offer_pm", "ask") for v in front[opening]}
    early = budget._curve(budget.prune(merged), cap)
    result = {}
    for name, curve in (("early", early), ("wait", wait)):
        result[name] = {
            limit: {key: point[key] for key in ("success", "contacts")}
            for limit, point in curve.items()
        }
    result["first_strict_win"] = next(
        (
            b
            for b in range(len(CASES) * cap + 1)
            if (point := budget.lookup(early, b))
            and point["success"] > budget.lookup(wait, b)["success"]
        ),
        None,
    )
    if cap == 2:
        result["balanced_at_40"] = budget.lookup(early, 40)["allocations"][0]
    return result


def _project(data):
    """Keep the curves and the two primary policy replays separate."""
    curves = {
        name: [{k: data["curves"][name][cap][k] for k in ("success", "contacts")} for cap in CAPS]
        for name in CONDITIONS
    }
    paths = [
        {
            "case": {k: path["case"][k] for k in ("intent", "delay", "note", "renew")},
            "best": _run(path["best"]),
            "wait": _run(path["wait"]),
        }
        for path in data["primary"]["paths"]
    ]
    return {
        "curves": curves,
        "joint": {str(cap): _joint(cap) for cap in (2, 3)},
        "primary": {"paths": paths},
    }


def render() -> str:
    """Embed regenerated results only. No model, network or saved run is needed."""
    data = json.dumps(_project(study()), allow_nan=False, ensure_ascii=False, separators=(",", ":"))
    data = data.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return template.replace("__HASH__", signature, 1).replace("__DATA__", data, 1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="new HTML file")
    args = parser.parse_args(argv)
    try:
        write_text(args.out, render())
    except OSError as exc:
        parser.error(str(exc))
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
