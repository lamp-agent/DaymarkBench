"""Create an offline, bilingual explorer of review budgets from released counts."""

import argparse
import json
import math
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from daymark.live.runner import read_json, write_text

RESULTS = Path(__file__).with_name("results.json")
_RANKINGS = ("uniform", "self", "peers", "votes", "votes_self", "votes_peers", "hindsight")
_CONTRASTS = {"primary": ("peers", "self"), "secondary": ("votes_peers", "votes")}
_BUDGETS = 30


def _numbers(values, size):
    if len(values) != size or any(
        type(x) not in (int, float) or not math.isfinite(x) for x in values
    ):
        raise ValueError(f"expected {size} finite numbers")
    return list(values)


def _curve(curve):
    total, missing = curve["total"], curve["missing"]
    if any(type(x) is not int or x < 0 for x in (total, missing)):
        raise ValueError("expected nonnegative counts")
    yields = {key: _numbers(curve["yields"][key], _BUDGETS) for key in _RANKINGS}
    for values in yields.values():
        if values[0] != 0 or values[-1] != total or values != sorted(values):
            raise ValueError("inconsistent yield curve")
        if any(v > h for v, h in zip(values, yields["hindsight"], strict=True)):
            raise ValueError("yield exceeds hindsight")
    contrasts = {}
    for key, (a, b) in _CONTRASTS.items():
        points = curve["contrasts"][key]
        if len(points) != _BUDGETS:
            raise ValueError("incomplete budget contrast")
        triples = []
        for i, point in enumerate(points):
            lo, delta, hi = _numbers(point, 3)
            # Each published quantity was independently rounded to eight decimals.
            if not lo <= delta <= hi or abs(yields[a][i] - yields[b][i] - delta) > 2e-8:
                raise ValueError("inconsistent contrast or missing-data bounds")
            triples.append([lo, delta, hi])
        contrasts[key] = triples
    return {"total": total, "missing": missing, "yields": yields, "contrasts": contrasts}


def _project(data):
    if data["protocol"] != "review-budget-v1":
        raise ValueError("unknown review protocol")
    targets = {}
    for key in ("votes", "majority"):
        source = data["targets"][key]
        targets[key] = {
            "all": _curve(source["all"]),
            "models": {tag: _curve(curve) for tag, curve in source["models"].items()},
        }
    names = targets["votes"]["models"].keys()
    if not names or names != targets["majority"]["models"].keys():
        raise ValueError("expected the same models for both targets")
    return targets


def render(data: dict | None = None, lang: str = "zh") -> str:
    """Embed just the numeric curves and endpoint names. Leave source records out."""
    if lang not in ("zh", "en"):
        raise ValueError("expected zh or en")
    payload = _project(read_json(RESULTS) if data is None else data)
    text = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    text = text.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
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
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
