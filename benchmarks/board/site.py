"""Build a standalone public website with local evidence and seven review pages."""

from __future__ import annotations

import base64
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmarks.holdout import model as transfer
from benchmarks.journey import intervention
from benchmarks.panel import recording
from daymark import __version__, sdk
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json

from .data import HERE, ROOT, board, source_ref
from .research import studies


def evidence():
    study = read_json(ROOT / "benchmarks/journey/robustness.json")
    ensure(
        study["sha256"] == digest({k: v for k, v in study.items() if k != "sha256"}),
        "journey replication summary changed",
    )
    ensure(
        len(study["seeds"]) == 64 and study["primary_weekly_limit"] == 4, "unexpected comparison"
    )
    limits = {}
    for item in study["panels"]:
        limit = item["weekly_limit"]
        ensure(limit not in limits, "duplicate budget")
        limits[limit] = {
            k: {
                f: v
                for f, v in stats.items()
                if f
                in (
                    "denominator",
                    "shared",
                    "reserve",
                    "delta",
                    "mean_per_opening",
                    "ci95",
                    "openings",
                )
            }
            for k, stats in item["outcomes"].items()
        }
    ensure(set(limits) == set(range(2, 7)), "expected five matched allowances")
    walkthrough = intervention.run(verify=True)
    examples = []
    for case in walkthrough["conditions"]:
        days = case["reserve_days"]
        if 2 in days:
            continue
        examples.append(
            {
                "days": days,
                "counts": case["counts"],
                "weeks": case["weeks"],
                "timeline": [
                    {
                        **{
                            k: r[k]
                            for k in (
                                "day",
                                "suite",
                                "contact",
                                "blocked",
                                "outcome",
                                "remaining_before",
                                "remaining_after",
                            )
                        },
                        "op": r["action"].get("op", "forecast"),
                    }
                    for r in case["timeline"]
                ],
            }
        )
    coverage = read_json(ROOT / "benchmarks/coverage/catalog/manifest.json")["counts"]
    return {
        "limits": limits,
        "examples": examples,
        "coverage": coverage,
        **studies(),
        "journey_sha256": study["sha256"],
        "version": __version__,
        "ref": source_ref(__version__),
    }


def _json(data):
    return json.dumps(
        data, separators=(",", ":"), sort_keys=True, ensure_ascii=True, allow_nan=False
    )


def render(data):
    script = (HERE / "app.js").read_text(encoding="utf-8")
    css = (HERE / "site.css").read_text(encoding="utf-8")
    markup = (HERE / "index.html").read_text(encoding="utf-8")
    raw = _json(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    signature = base64.b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return (
        markup.replace("@@HASH@@", signature)
        .replace("@@CSS@@", css)
        .replace("@@JS@@", script)
        .replace("@@DATA@@", raw)
    )


def _reviews():
    # A compact example of every engine, using either an identified control or
    # a recorded rollout. Recordings are reconstructed without providers.
    runs = {
        "personal": sdk.evaluate("personal", "stale", seeds=[4000]),
        "proactive": sdk.evaluate(
            "proactive",
            "defer",
            seeds=range(2000, 2003),
            signals=["aligned", "silent"],
            profiles=["delegate", "review"],
        ),
        "lifelong": sdk.evaluate("lifelong", "stale", seeds=[300], session="decision"),
        "twin": sdk.evaluate("twin", "adaptive", seeds=[200], views=["own", "swapped", "updated"]),
        "journey": sdk.evaluate("journey", "reserve", seeds=[0], contacts=4, guard=True),
        "delegation": recording.replay(
            read_json(ROOT / "benchmarks/panel/records/q27-ledger.json")
        ),
        "holdout": transfer.verify(read_json(ROOT / "benchmarks/holdout/qwen.json"))["flags"],
    }
    for name, run in runs.items():
        yield f"review/{name}.html", sdk.report(run).encode("utf-8")


def files(data):
    return {
        ".nojekyll": b"",
        "index.html": render(data).encode("utf-8"),
        "scores.json": (_json(data["board"]) + "\n").encode("utf-8"),
        **dict(_reviews()),
    }


def build(*, complete=False):
    research = evidence()
    if complete:
        ensure(research.get("orders"), "missing workflow order study")
        ensure(research.get("calendar"), "missing service order study")
    return {"board": board(complete=complete), "research": research}


def site(directory, *, verify=False, complete=False):
    directory = Path(directory)
    if not verify:
        ensure(not directory.exists(), "choose a fresh site directory")
    data = build(complete=complete)
    bundle = files(data)
    bundle["SHA256SUMS.txt"] = "".join(
        f"{sha256(payload).hexdigest()}  {name}\n" for name, payload in sorted(bundle.items())
    ).encode("utf-8")
    if verify:
        ensure(directory.is_dir() and not directory.is_symlink(), "expected a website directory")
        found = set()
        for item in directory.rglob("*"):
            ensure(not item.is_symlink(), "invalid link in site")
            if item.is_file():
                found.add(item.relative_to(directory).as_posix())
        ensure(found == set(bundle), "website file list differs")
        for name, content in bundle.items():
            ensure((directory / name).read_bytes() == content, f"published {name} differs")
    else:
        directory.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=directory.parent) as stage:
            base = Path(stage) / "site"
            for name, content in bundle.items():
                path = base / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(content)
            base.rename(directory)
    return data["board"]
