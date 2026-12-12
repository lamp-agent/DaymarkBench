"""Reproduce both published Live reports, crossover scores and paired differences."""

import hashlib
import json
from pathlib import Path

from daymark.live.catalog import WORLDS, digest, ensure
from daymark.live.crossover import crossover
from daymark.live.metrics import compare
from daymark.live.model import _SYSTEM
from daymark.live.runner import read_json, verify

ROOT = Path(__file__).resolve().parent


def load(view):
    report = verify(read_json(ROOT / f"{view}.json"))
    ensure(report["agent"] == "model" and report["view"] == view, "unexpected agent or condition")
    ensure(
        report["worlds"] == list(WORLDS) and report["seeds"] == [0], "unexpected evaluation slice"
    )
    expected = hashlib.sha256(_SYSTEM.encode()).hexdigest()
    ensure(report["metadata"]["prompt_sha256"] == expected, "model prompt changed")
    usage = report["usage"]
    ensure(
        usage["requests"] - usage["retries"] == sum(r["calls"] for r in report["rows"]),
        "unexpected request count",
    )
    return report


def results():
    a, b = load("no-history"), load("full")
    ensure(a["metadata"] == b["metadata"] and a["digest"] == b["digest"], "unmatched conditions")
    return {
        "full": crossover(b),
        "no-history": crossover(a),
        "full_minus_no_history": compare(a["rows"], b["rows"]),
    }


if __name__ == "__main__":
    actual = results()
    ensure(digest(actual) == digest(read_json(ROOT / "analysis.json")), "archived analysis differs")
    print(json.dumps(actual["full_minus_no_history"], indent=2))
    print("Verified both Live reports and their crossover analyses offline.")
