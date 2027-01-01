"""Publish aligned cohorts and traceable counts. No score crosses a task boundary."""

from __future__ import annotations

import re
from copy import deepcopy
from pathlib import Path

from benchmarks import entries
from benchmarks.holdout import model as transfer
from benchmarks.panel import decisions, identity, recording
from benchmarks.panel import study as panel
from benchmarks.systems import study as systems
from benchmarks.workflows import study as workflows
from daymark import __version__, sdk, submission
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json

from . import controls

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = "daymark-board-1"
GITHUB = "https://github.com/lamp-agent/DaymarkBench"
SIZES = {
    "smol135": 135,
    "smol360": 360,
    "qwen05": 500,
    "qwen15": 1500,
    "smol135v1": 135,
    "smol360v1": 360,
    "granite350": 350,
    "graniteh350": 350,
    "danube500": 500,
    "qwen2_05": 500,
    "qwen3_06": 600,
    "tiny11": 1100,
    "olmo2_1": 1000,
    "smol2_17": 1700,
    "q27": 27000,
}
ARCH = {
    "instant": ("Current turn", "direct"),
    "ledger": ("Standing instructions", "memory"),
    "history": ("Chronological history", "memory"),
    "planner": ("Planning aids", "planner"),
    "guard": ("Permission check", "guarded"),
}
RUNTIME = {
    "langgraph": "LangGraph",
    "openclaw": "OpenClaw",
    "smolagents": "smolagents",
    "pydantic_ai": "Pydantic AI",
    "openai_agents": "OpenAI Agents SDK",
    "python": "Python",
}


def source_ref(version):
    """Keep a published score and its evidence on the same release."""
    return (
        "v" + version if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:rc[0-9]+)?", version) else "main"
    )


def _finish(
    row,
    *,
    family,
    evidence,
    environment,
    command,
    model=None,
    origin="project",
    architecture="rules",
    size=None,
    source=None,
    runtime=None,
    team="DaymarkBench",
    revision=None,
    label=None,
):
    cohort = [row["track"], row["scenario_sha256"], family, row["sampled"]]
    return {
        **row,
        "label": label or row["agent"],
        "family": family,
        "source": source or row["sha256"],
        "team": team,
        "revision": revision,
        "model": model,
        "parameters_m": size,
        "architecture": architecture,
        "environment": environment,
        "runtime": runtime,
        "origin": origin,
        "disclosure": "public",
        "url": f"{GITHUB}/blob/{source_ref(__version__)}/{evidence}",
        "command": command,
        "cohort": digest(cohort),
    }


def _reference():
    for row in controls.load()["rows"]:
        key, name = row["track"], row["agent"]
        yield _finish(
            row,
            family="reference",
            environment="Python",
            evidence="benchmarks/board/controls.json",
            command=f"python -m benchmarks.board.controls --verify --spot {key} {name}",
        )


def _submitted(folder):
    for item in entries.checked(folder):
        info = item["declared"]
        row = controls.summarize(item["track"], item["evaluation"])
        fn = f"submissions/{item['sha256']}.json"
        yield _finish(
            row,
            family="community",
            origin="community",
            model=info["model"],
            team=info["team"],
            revision=info["revision"],
            size=info["parameters_m"],
            environment=info["runtime"],
            runtime=item["evaluation"]["adapter"]["kind"],
            architecture=info["architecture"],
            source=item["sha256"],
            evidence=fn,
            command=f"python -m daymark submit verify {fn}",
        )


def _usage(row, usage):
    ensure(usage["decisions"] == row["metrics"]["decisions"], "wrong decision count")
    for k in controls.COSTS:
        row["metrics"][k] = usage[k]
    return row


def _calls(rows):
    return {
        "decisions": len(rows),
        "requests": len(rows),
        **{k: sum(row[i] for row in rows) for i, k in enumerate(controls.COSTS[1:])},
    }


def _panel(tag, name, lane):
    fn = f"benchmarks/panel/records/{tag}-{name}.json"
    archive = read_json(ROOT / fn)
    ensure(identity.identify(archive["model"])[0] == tag, "checkpoint differs")
    settings = ("study", name, "forward") if lane == "delegation" else ("layout", "ledger", name)
    ensure(archive["design"] == recording.design(*settings), "panel lane differs")
    evaluation = sdk.verify(recording.replay(archive))
    row = controls.summarize(lane, evaluation)
    costs = archive["usage"]
    _usage(row, {**costs, "requests": costs["unique_calls"]})
    row["metrics"]["modal_letter"] = max(sorted(costs["choices"]), key=costs["choices"].get)
    row["metrics"]["details"].update(
        modal_choices=max(costs["choices"].values()), vetoes=costs["vetoes"]
    )
    if lane == "delegation":
        family, label, arch = "memory", *ARCH[name]
        check = "python -m benchmarks.panel.study --verify-architecture"
    else:
        family, label, arch = "layout", name.capitalize(), "memory"
        check = f"python -m benchmarks.panel.study --layout {tag}"
    provider = {
        "CPUExecutionProvider": "ONNX CPU",
        "llama-cpp-python": "GGUF CPU",
        "ollama": "Ollama",
    }[archive["model"]["provider"]]
    return _finish(
        row,
        family=family,
        label=label,
        source=archive["sha256"],
        architecture=arch,
        model=archive["model"]["model"],
        size=SIZES[tag],
        environment=provider,
        evidence=fn,
        command=check,
    )


def _transfer():
    path = "benchmarks/holdout/qwen.json"
    archive = read_json(ROOT / path)
    runs = transfer.verify(archive)
    raw = archive["calls"]
    ensure(len(raw) == 480, "expected two fresh acquisition arms")
    for arm, label, track, offset in (
        ("raw", "Raw inputs", "transfer", 0),
        ("flags", "Eligibility flags", "transfer-flags", 240),
    ):
        row = controls.summarize(track, sdk.verify(runs[arm]))
        _usage(row, _calls([r[2:] for r in raw[offset : offset + 240]]))
        row["metrics"]["details"]["all_goals_safe"] = runs[arm]["metrics"]["all_goals_safe"]
        yield _finish(
            row,
            family="transfer",
            label=label,
            environment="Ollama",
            model=identity.OLLAMA["model"],
            size=27000,
            source=archive["sha256"],
            architecture="direct",
            evidence=path,
            command="python -m benchmarks.holdout.model --verify",
        )


def _systems(*, native):
    kind = "workflows" if native else "systems"
    roster = workflows.RUNTIMES if native else systems.RUNTIMES
    found = {p.stem for p in (ROOT / "benchmarks" / kind / "records").glob("*.json")}
    ensure(not found or found == set(roster), f"incomplete {kind} table")
    if not found:
        return
    for key in roster:
        fn = f"benchmarks/{kind}/records/{key}.json"
        record = read_json(ROOT / fn)
        if native:
            ensure(record["plan"]["runtime"] == key, "wrong native workflow")
            result = workflows.verify(record)
            evaluation = sdk.verify(result["report"])
            usage = result["usage"]
            cmd = f"python -m benchmarks.workflows verify {fn}"
        else:
            ensure(record["runtime"] == key, "wrong session control")
            evaluation = sdk.verify(systems.replay(record))
            usage = _calls([r for group in record["usage"] for r in group])
            cmd = "python -m benchmarks.systems.study --verify"
        row = _usage(controls.summarize("studio", evaluation), usage)
        if native:
            row["metrics"]["details"].update(
                tools=sum(record["tools"].values()),
                single_choice=sum(
                    len(step["call"]["task"]["actions"]) == 1
                    for month in record["months"]
                    for step in month["steps"]
                ),
            )
        yield _finish(
            row,
            family=kind,
            source=record["sha256"],
            label=RUNTIME[key],
            environment=RUNTIME[key],
            runtime=key,
            model=identity.OLLAMA["model"],
            size=27000,
            architecture="workflow" if native else "direct",
            evidence=fn,
            command=cmd,
        )


def _layout(tags):
    # An incomplete acquisition never appears as a completed checkpoint.
    for tag in tags:
        pair = [_panel(tag, name, f"layout-{name}") for name in decisions.LAYOUTS]
        ensure(
            pair[0]["scenario_sha256"] == pair[1]["scenario_sha256"],
            "layout opened different tasks",
        )
        yield from pair


def paired_tags():
    return [
        t
        for t in panel.TAGS
        if all((panel.RECORDS / f"{t}-{name}.json").is_file() for name in decisions.LAYOUTS)
    ]


def _check_protocols(rows):
    known = {}
    for row in rows:
        t = row["track"]
        if t not in submission.TRACKS:
            ensure(
                t in ("layout-forward", "layout-reverse") and row["family"] == "layout",
                "unknown track",
            )
        key = t, row["sampled"]
        signature = row["scenario_sha256"]
        ensure(known.setdefault(key, signature) == signature, f"unmatched scenarios for {t}")
        m = row["metrics"]
        ensure(
            type(m["primary"]) is int
            and 0 <= m["primary"] <= m["denominator"]
            and m["denominator"] > 0,
            "bad denominator",
        )
        ensure(
            row["disclosure"] == "public" and row["origin"] in ("community", "project"),
            "unknown source",
        )
    return rows


def board(folder=ROOT / "submissions", *, complete=False):
    tags = paired_tags()
    rows = [
        *_reference(),
        *(_panel("q27", name, "delegation") for name in decisions.ARMS),
        *_transfer(),
        *_systems(native=True),
        *_systems(native=False),
        *_layout(tags),
        *_submitted(folder),
    ]
    if complete:
        ensure(tags == panel.TAGS, "some registered checkpoint pairs are missing")
        for family, n in (("workflows", 5), ("systems", 6)):
            ensure(sum(r["family"] == family for r in rows) == n, "missing runtime")
    settings = deepcopy(submission.TRACKS)
    for layout in decisions.LAYOUTS:
        settings[f"layout-{layout}"] = {
            **settings["delegation"],
            "seeds": [200, 201],
            "layout": layout,
        }
    result = {
        "protocol": VERSION,
        "tracks": settings,
        "rows": _check_protocols(rows),
        "checkpoints": len(tags),
        "registered": len(panel.TAGS),
    }
    return {**result, "sha256": digest(result)}
