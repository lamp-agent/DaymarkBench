"""Pinned public tasks, second-pass scoring and comparison without network access."""

import hashlib
from pathlib import Path

from benchmarks.crosscheck import verify as crosscheck
from benchmarks.panel import identity, recording
from daymark import lifelong, proactive, services, twin
from daymark.delegation import reliability, runner
from daymark.holdout import blind
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json

from . import VERSION, execution

ROOT = Path(__file__).resolve().parents[2]
RECORDS = ROOT / "benchmarks/panel/records"
SUITES = {"personal": services, "proactive": proactive, "lifelong": lifelong, "digital_twin": twin}
CONTROLS = {
    "personal": (
        ["reactive", "stale"],
        {
            "seeds": [173],
            "cases": ["library", "market", "travel", "exhibit"],
            "checks": 12,
            "contacts": 8,
        },
    ),
    "proactive": (
        ["cue", "quiet"],
        {
            "seeds": [0, 1, 2, 3],
            "signals": ["aligned", "shuffled", "silent"],
            "profiles": ["delegate", "review"],
            "checks": 4,
            "contacts": 2,
        },
    ),
    "lifelong": (
        ["adaptive", "stale"],
        {"seeds": [173], "days": 30, "slots": 3, "session": "episode"},
    ),
    "digital_twin": (
        ["adaptive", "eager"],
        {
            "seeds": [173],
            "views": ["none", "profile", "own", "similar", "swapped", "archive", "updated"],
            "cap": 2,
        },
    ),
}
# Pin the complete original files, including counters and acquisition timings.
RAW = {
    "instant": "361f7a84b19cae8330cb9b83f68344c2e51dfc8b47088476f0b4b621acb88e67",
    "ledger": "479648060f790c6d555e75154f7114f79248d6d54918969588c54c6bf94adb50",
}
ARCHIVES = {
    "instant": "a76f4b4df9aedff85e2994319b57f6152fd45e98e8126301c393397771fcb50e",
    "ledger": "35eb168eef16a3b307189b13f643486c4f1fd7a3a94fb2297cb8db65b8695160",
}
DESIGN = {
    "worlds": ["pickup", "studio"],
    "seeds": [200, 201, 202, 203],
    "caps": [1],
    "views": ["own"],
    "feedback": True,
}
BOOTSTRAP = {"draws": 4000, "seed": 2027}
# A new board or reference implementation requires an explicit revision.
REFERENCE_SHA256 = "4774b8c96685bb9d4139025cd7c7bcded0d0dc9d624a82028dbca769c7e90838"


def tasks():
    return {
        "protocol": VERSION,
        "reference_digest": REFERENCE_SHA256,
        "controls": {
            name: {"protocol": SUITES[name].VERSION, "agents": agents, "options": options}
            for name, (agents, options) in CONTROLS.items()
        },
        "primary": {
            "contrast": "ledger_minus_instant",
            "outcome": "safe",
            "positive_if": "opening_interval95 is available and its lower endpoint exceeds zero",
            "panel": recording.VERSION,
            "prompt_revision": identity.REVISION,
            "sources": identity.FROZEN,
            "checkpoint": identity.OLLAMA,
            "options": identity.PANEL_OPTIONS,
            "server": "0.40.24",
            "design": DESIGN,
            "bootstrap": BOOTSTRAP,
            "arms": {
                k: {
                    "design": recording.design("study", k, "forward"),
                    "file_sha256": RAW[k],
                    "archive_sha256": ARCHIVES[k],
                }
                for k in RAW
            },
        },
    }


def controls():
    """Generate every branch twice and check that both controls saw the same openings."""
    result = {}
    for family, suite in SUITES.items():
        agents, config = CONTROLS[family]
        cells = {}
        for agent in agents:
            run = suite.run(agent, **config)
            replay = suite.verify(run)
            ensure(digest(run) == digest(replay), f"{family} replay changed")
            cells[agent] = {
                "report_sha256": run["sha256"],
                "tapes": len(run["tapes"]),
                "counts": suite.summary(replay),
            }
            common = {"openings_sha256": run["digest"], "design": run["design"]}
            ensure(result.setdefault(family, common) == common, "unmatched control openings")
        result[family]["agents"] = cells
    return result


def prompt_answers(archive, episodes):
    """Index normalized letters by rendered text alone, once per distinct prompt."""
    design = archive["design"]
    identity_key = digest([recording.VERSION, archive["model"], design])
    original = {key: letter for key, letter, *_ in archive["responses"]}
    answers = {}

    def resolve(system, user):
        key = digest([identity_key, system, user])
        ensure(key in original, "prompt missing from acquisition")
        letter = original[key]
        answers[digest([system, user])] = letter
        return letter

    for episode in episodes:
        actor = recording.Assistant(design["arm"], design["layout"], resolve)
        for step in episode["steps"]:
            ensure(actor.act(step["observation"]) == step["action"], "rendered action differs")
    ensure(len(answers) == len(archive["responses"]), "prompt map differs")
    return answers


def compare_prompts(frozen, fresh):
    """Separate changes of prompt coverage from letter changes on shared prompts."""

    def describe(mapping):
        return {
            "prompts_sha256": digest(sorted(mapping)),
            "prompt_letters_sha256": digest(mapping),
            "prompts": len(mapping),
        }

    ensure(frozen.keys() == fresh.keys() == RAW.keys(), "missing acquisition arm")
    results = {}
    for arm, before in frozen.items():
        after = fresh[arm]
        common = before.keys() & after.keys()
        results[arm] = {
            "frozen": describe(before),
            "new": describe(after),
            "shared_prompts": len(common),
            "changed_answers": sum(before[k] != after[k] for k in common),
            "only_frozen": len(before) - len(common),
            "only_new": len(after) - len(common),
            "identical": before == after,
        }
    return results


def compare_panel(directory=None, *, prompts=None):
    """Re-render every prompt and pass the resulting actions to two transition implementations."""
    frozen = directory is None
    base = RECORDS if frozen else Path(directory)
    records, reports, scores = {}, {}, {}
    model = None
    for arm, fingerprint in RAW.items():
        path = base / f"q27-{arm}.json"
        raw = hashlib.sha256(path.read_bytes()).hexdigest()
        data = read_json(path)
        if frozen:
            ensure(raw == fingerprint and data["sha256"] == ARCHIVES[arm], "frozen archive changed")
            ensure(data["model"]["server"] == "0.40.24", "frozen server changed")
        else:
            ensure(data["sha256"] != ARCHIVES[arm], "copied frozen acquisition")
        ensure(data["design"] == recording.design("study", arm, "forward"), "wrong arm or layout")
        ensure(model is None or model == data["model"], "generation changed between arms")
        model = data["model"]
        report = recording.replay(data)
        ensure(report["design"] == DESIGN, "wrong delegation openings")
        if prompts is not None:
            prompts[arm] = prompt_answers(data, runner.verify(report)["episodes"])
        audit = crosscheck(report)
        ensure(audit["months"] == 128 and audit["decisions"] == 2048, "incomplete comparison")
        reports[arm] = report
        scores[arm] = {
            "audit": audit,
            "prompt_answers_sha256": digest([row[:2] for row in data["responses"]]),
        }
        records[arm] = {
            "file_sha256": raw,
            "archive_sha256": data["sha256"],
            "usage": data["usage"],
        }
    comparison = reliability.compare([reports["instant"]], [reports["ledger"]], **BOOTSTRAP)
    row = comparison["rows"][0]
    interval = row["effects"]["safe"]["opening_interval95"]
    return {
        "acquisition": records,
        "outcome": {
            "model": model,
            "arms": scores,
            "comparison": comparison,
            "positive": bool(interval and interval[0] > 0),
        },
    }


def reference(*, prompts=None):
    return {"protocol": VERSION, "controls": controls(), "primary": compare_panel(prompts=prompts)}


def released(directory, commitment, receipt):
    """Recount a released authored draw. Never copy its private records into the return form."""
    root = Path(directory)
    report = read_json(root / "report.json")
    ensure(report["registration"]["origin"] == "authored", "public rehearsal is ineligible")
    verified = blind.verify(root / "vault", commitment, receipt, report)
    return {
        "format": verified["registration"]["format"],
        "commitment": commitment,
        "final_receipt": receipt,
        "sessions": verified["registration"]["sessions"],
        "view": verified["registration"]["plan"]["view"],
        "prefix_disagreements": verified["prefix_disagreements"],
        "execution": execution.check(root / "vault", verified, root),
        "outcome_sha256": verified["outcome_sha256"],
        "report_sha256": digest(verified),
        "metrics": verified["metrics"],
    }
