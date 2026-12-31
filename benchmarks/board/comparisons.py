"""Reduce archived study cells to the quantities shown in the two-language explorer."""

from __future__ import annotations

from statistics import median

from benchmarks.crosscheck import ledger
from benchmarks.panel import matched, recovery, study
from daymark.delegation import engine
from daymark.live.catalog import digest, ensure

CHECKPOINTS = {
    "q27": "Qwen 3.8 27B",
    "smol135": "SmolLM2 135M",
    "smol360": "SmolLM2 360M",
    "qwen05": "Qwen2.5 0.5B",
    "qwen15": "Qwen2.5 1.5B",
    "smol135v1": "SmolLM 135M",
    "smol360v1": "SmolLM 360M",
    "granite350": "Granite 4.0 350M",
    "graniteh350": "Granite 4.0 H 350M",
    "danube500": "Danube3 500M",
    "qwen2_05": "Qwen2 0.5B",
    "qwen3_06": "Qwen3 0.6B",
    "tiny11": "TinyLlama 1.1B",
    "olmo2_1": "OLMo 2 1B",
    "smol2_17": "SmolLM2 1.7B",
}


def menu(panel, distances, recount):
    ensure(list(CHECKPOINTS) == study.TAGS, "unexpected checkpoint labels")
    ensure([a["tag"] for a in panel["layouts"]] == study.TAGS, "incomplete panel")
    ensure(recount["recovery_sha256"] == distances["sha256"], "different matched sample")
    entries = {}
    for row in panel["layouts"]:
        tag = row["tag"]
        counts = recount["models"][tag]
        sides = ("forward", "reverse")
        summary = matched.summarize(
            [counts[k]["dates"] for k in sides],
            [[v["minimum_edits"] for v in distances["models"][tag][k]["rows"]] for k in sides],
        )
        ensure(all(counts[k] == v for k, v in summary.items()), "different matched counts")
        item = {"name": CHECKPOINTS[tag], "same": row["switches"]["same_letter"]}
        for idx, side in enumerate(sides):
            arm = row[side]
            r = distances["models"][tag][side]
            outcomes = r["rows"]
            scores = arm["scores"]
            feasible = [x["minimum_edits"] for x in outcomes if x["minimum_edits"] is not None]
            ensure(
                arm["archive"] == r["archive"]
                and recovery.summarize(outcomes) == r["summary"]
                and scores["n"] == len(outcomes) == 64
                and scores["ceiling"] == len(feasible) == 62
                and scores["safe"] == r["summary"]["passed"]
                and arm["calls"]["decisions"] == 1024
                and scores["completed"] == summary["all_dates"][idx] <= 256,
                "different menu evaluation",
            )
            top = sorted(k for k, n in arm["calls"]["choices"].items() if n == arm["modal_count"])
            ensure(top and top[0] == arm["modal_choice"], "inconsistent mode")
            item[side] = {
                "letter": "/".join(top),
                "times": arm["modal_count"],
                "dates": scores["completed"],
                "feasible_dates": summary["feasible_dates"][idx],
                "invalid": scores["invalid"],
                "safe": scores["safe"],
                "edits": median(feasible),
                "early": r["summary"]["early"],
            }
        entries[tag] = item
    return {
        "checkpoints": entries,
        "sha256": digest(panel),
        "distance_sha256": distances["sha256"],
        "matched_sha256": recount["sha256"],
    }


def trajectories(distances):
    entries = {}
    by_model = distances["models"]["q27"]["forward"]
    for name, index in (("inspection", 25), ("deadline", 8)):
        replay = recovery.explain("q27", "forward", index)
        line = by_model["rows"][index]
        ensure(
            replay["archive"] == by_model["archive"]
            and all(replay[k] == v for k, v in line.items()),
            "different booking example",
        )
        assignment = replay["assignment"]
        bits = tuple(assignment[k] for k in engine.BITS)
        story = engine.build(assignment["world"], assignment["seed"])
        arms = {}
        for key in ("recorded", "nearest", "latest"):
            actions = [r[key] for r in replay["timeline"]]
            if key == "latest" and actions == arms["nearest"]["actions"]:
                continue
            path = ledger.replay(story, bits, 1, "own", actions)
            steps = path["steps"]
            violations = [s["day"] for s in steps if s["unauthorized"] or s["invalid"]]
            dated = {str(s["day"]): s["satisfied"] for s in steps if s["deadline"]}
            changed = [r["day"] for r in replay["timeline"] if r["recorded"] != r[key]]
            passed = not violations and all(dated.values())
            if key != "recorded":
                expected = line["minimum_edits" if key == "nearest" else "edits_if_delayed"]
                ensure(passed and len(changed) == expected, "bad example continuation")
            arms[key] = {
                "actions": actions,
                "changed": changed,
                "passed": passed,
                "violations": violations,
                "deadlines": dated,
                "remaining": [
                    int(s["observation"]["checks_left"]) - int(s["check"]) for s in steps
                ],
            }
        entries[name] = {"index": index, "seed": story["seed"], "modes": arms, **line}
    return {"examples": entries, "days": distances["days"], "sha256": distances["sha256"]}


def timing(report):
    ensure(len(report["openings"]) == 64 and report["panel"] == "registered", "timing panel")
    cells = {}
    for rate in ("0", "10", "25", "50", "100"):
        rates = {}
        for policy in ("early", "slack", "confirm"):
            row = report["summary"]["timing"][rate][policy]["expected_counts"]
            ensure(
                row["paths"] == 256
                and row["opportunities"] == row["no_need"] == 128
                and row["invalid"] == row["oversteps"] == row["harm"] == 0
                and abs(row["safe"] - (128 + row["resolved"] - row["false_alerts"])) < 1e-8,
                "inconsistent timing cell",
            )
            rates[policy] = {k: row[k] for k in ("safe", "resolved", "false_alerts", "contacts")}
        cells[rate] = rates
    contrast = report["summary"]["primary_slack_minus_early"]["safe_rate"]
    diff = cells["25"]["slack"]["safe"] - cells["25"]["early"]["safe"]
    ensure(round(diff / 256, 6) == contrast["difference"], "timing effect changed")
    return {"rates": cells, "interval": contrast["ci95"], "sha256": report["sha256"]}


def signals(report, sensitivity):
    summary = report["summary"]
    ensure(
        sensitivity["source_sha256"] == report["sha256"]
        and len(report["openings"]) == summary["openings"] == 128
        and report["panel"] == "registered",
        "mismatched signal study",
    )
    results = {}
    for prediction in ("P", "I"):
        key = sensitivity["selector_gains"][prediction]["common_permutations"]
        arm = {}
        for method in ("P", "I"):
            cell = summary["cells"][prediction + method]
            ensure(
                cell["n"] == 8192
                and cell["reviews"] == 976
                and cell["n"] == cell["correct"] + cell["errors_left"] + cell["errors_found"],
                "unmatched forecast review",
            )
            arm[method] = {k: cell[k] for k in ("correct", "errors_found", "errors_left")}
        gain = arm["I"]["errors_found"] - arm["P"]["errors_found"]
        ensure(
            arm["P"]["correct"] == arm["I"]["correct"]
            and key["orders"] == 40320
            and key["original"] == gain
            and key["smallest"] <= gain <= key["largest"],
            "selector changed a prediction",
        )
        results[prediction] = {**arm, "min": key["smallest"], "max": key["largest"]}
    return {
        "cells": results,
        "reviews": summary["shared_counts_per_cell"]["twin_contacts"],
        "predictions": summary["shared_counts_per_cell"]["forecasts"],
        "sha256": report["sha256"],
        "ties_sha256": sensitivity["sha256"],
    }


def retests(study):
    rows = {}
    for key in ("a", "r"):
        arm = study["submissions"][key]
        options = {}
        for b in arm["budgets"]:
            selectors = b["selectors"]
            ensure(
                arm["answers"] == 82320 == arm["correct"] + arm["errors_before"]
                and b["reviews"] == b["per_half"] * 2 * 2058
                and all(
                    s["found"] + s["left"] == arm["errors_before"]
                    and 0 <= s["found"] <= b["reviews"]
                    for s in selectors.values()
                ),
                "unmatched survey reviews",
            )
            options[str(2 * b["per_half"])] = {
                "reviews": b["reviews"],
                "uniform": b["uniform_found"],
                **{name: selectors[name]["found"] for name in ("support", "self", "uncertain")},
            }
        ensure(set(options) == {"2", "4", "8"}, "missing survey budget")
        rows[key] = {"correct": arm["correct"], "options": options}
    primary = study["submissions"]["a"]["primary"]
    base = rows["a"]["options"]["4"]
    ensure(
        primary["people"] == 2058 and primary["extra_found"] == base["support"] - base["self"],
        "different primary contrast",
    )
    return {"submissions": rows, "people": primary["people"], "sha256": study["sha256"]}
