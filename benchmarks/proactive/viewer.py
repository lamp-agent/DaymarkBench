"""Explore the timing study in a single bilingual offline page."""

import argparse
import json
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_text
from daymark.proactive import PROFILES, SIGNALS, run
from daymark.proactive.catalog import build
from daymark.proactive.engine import play
from daymark.proactive.services import SERVICES

from .study import ARCHIVE, SEEDS

POLICIES = ("cue", "defer", "clock")


def _timeline(story, tape):
    decisions = iter(tape["actions"])
    day = play(story, 4, 2, lambda _: next(decisions))
    ensure(digest(day) == tape["trace_sha256"], "day replay differs")
    return {
        "actions": [
            [tick, a["service"], a["op"]]
            for tick, a in enumerate(tape["actions"])
            if a["op"] != "wait"
        ],
        "resolved": {
            name: row["write"]["committed"]
            for name, row in day["outcomes"].items()
            if not row["without_help"]["ok"] and row["actual"]["ok"]
        },
        "updated": {
            name: row["actual"]["state"] for name, row in day["outcomes"].items() if row["write"]
        },
    }


def _data(archive, seeds):
    reports = {
        name: run(name, seeds=list(seeds), profiles=list(PROFILES), signals=list(SIGNALS))
        for name in POLICIES
    }
    for name, report in reports.items():
        ensure(report["sha256"] == archive["run_sha256"][name], "timing archive differs")
    days, records = [], {}
    for i, tape in enumerate(reports["cue"]["tapes"]):
        story = build(tape["seed"], tape["signal"], tape["profile"])
        records[str(tape["seed"])] = {
            s: {k: v for k, v in case["record"].items() if k != "options"}
            for s, case in story["cases"].items()
        }
        days.append(
            {
                "number": i,
                "seed": tape["seed"],
                "profile": tape["profile"],
                "signal": tape["signal"],
                "windows": {
                    s: [c["opens"], c["cutoff"], tape["services"][s] in ("resolved", "missed")]
                    for s, c in story["cases"].items()
                },
                "availability": "".join(p[0] for p in story["presence"]),
                "until": {s: sum(s in slots for slots in story["allowed"]) - 1 for s in SERVICES},
                "cues": {
                    msg["service"]: tick
                    for tick, alerts in enumerate(story["cues"])
                    for msg in alerts
                    if story["brief"]["subjects"][msg["service"]] == msg["subject"]
                },
                "actors": {a: _timeline(story, r["tapes"][i]) for a, r in reports.items()},
            }
        )
    cells = [{"policy": name, **row} for name, report in reports.items() for row in report["cells"]]
    return {"days": days, "cells": cells, "records": records}


def render(lang="zh"):
    ensure(lang in ("zh", "en"), "expected zh or en")
    payload = json.dumps(
        _data(read_json(ARCHIVE), SEEDS), ensure_ascii=True, allow_nan=False, separators=(",", ":")
    )
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = Path(__file__).with_name("timing.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return (
        template.replace("__LANG__", "zh-CN" if lang == "zh" else "en")
        .replace("__HASH__", signature)
        .replace("__DATA__", payload)
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--lang", choices=("zh", "en"), default="zh")
    args = cli.parse_args(argv)
    try:
        ensure(not args.out.exists(), "choose a new output path")
        write_text(args.out, render(args.lang))
        print("Open", args.out)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
