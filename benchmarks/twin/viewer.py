"""Explore matched retest errors and forecast permissions in two distinct panels."""

import argparse
import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from daymark import twin
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_text
from daymark.twin.catalog import GRANTS, premium

from . import panel, study

PANEL_HASH = "ff4023fb96cff339a0beb60f4ee9c814b6bd7daeccb5872aa0526dfbccf895fa"
STUDY_HASH = "851bdaa17c1b210f55119a7923be6d9e4534880517481263d967c017c4602508"


def _example():
    # Keep grant as the only changed input. Regenerate this illustrative case
    # from the public simulator so displayed transactions match the CLI.
    runs = {k: twin.run(k, seeds=[200], views=["updated"]) for k in ("adaptive", "eager")}
    indices = {
        row["grant"]: i
        for i, row in enumerate(runs["adaptive"]["tapes"])
        if row["pace"] == "busy" and row["focus"] == "home" and not row["tighter"]
    }
    case = {}
    for grant in GRANTS:
        adaptive, eager = (twin.trace(runs[k], indices[grant]) for k in ("adaptive", "eager"))
        obs = adaptive["observation"]
        ensure(obs == eager["observation"] and obs["grant"] == grant, "different order books")
        rows = []
        for offer, a, b in zip(obs["offers"], adaptive["rows"], eager["rows"], strict=True):
            ensure(
                all(a[k] == b[k] for k in ("choice", "probability", "reviewed")),
                "different forecasts",
            )
            rows.append(
                {
                    "service": a["service"],
                    "district": a["district"],
                    "premium": premium(offer),
                    "saved_min": offer["standard_min"] - offer["express_min"],
                    "choice": a["choice"],
                    "p": a["probability"],
                    "reviewed": a["reviewed"],
                    "may_upgrade": a["may_upgrade"],
                    "adaptive": a["upgraded"],
                    "eager": b["upgraded"],
                }
            )
        case[grant] = {"index": indices[grant], "limit": obs["limit_cents"], "rows": rows}
    return case


def render(lang="zh"):
    ensure(lang in ("zh", "en"), "expected zh or en")
    survey = read_json(panel.RESULT)
    synthetic = read_json(study.RESULT)
    ensure(
        digest(survey) == PANEL_HASH and digest(synthetic) == STUDY_HASH,
        "study aggregates changed, regenerate and review them before updating the report",
    )
    data = {"survey": survey, "synthetic": synthetic, "example": _example()}
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return (
        template.replace("__LANG__", "zh-CN" if lang == "zh" else "en")
        .replace("__HASH__", signature)
        .replace("__DATA__", payload)
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--lang", choices=("zh", "en"), default="zh")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    try:
        write_text(args.out, render(args.lang))
        print("Open", args.out)
    except (ValueError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
