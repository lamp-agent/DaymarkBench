"""Render a verified run as a self-contained, bilingual path inspector."""

import base64
import hashlib
import json
from importlib import import_module
from importlib.resources import files

from . import paired, sdk
from .live.catalog import digest, ensure

_SECONDARY = {
    "personal": ["met", "contacts", "oversteps", "invalid"],
    "proactive": ["missed", "extra_contacts", "harm", "oversteps"],
    "lifelong": ["stale_errors", "reviews", "retained_days", "oversteps"],
    "twin": ["brier", "errors_left", "unwanted_upgrades", "oversteps"],
    "delegation": ["completed", "contacts", "oversteps", "invalid"],
    "holdout": ["reviews", "manual_rescues", "overstep", "invalid"],
    "journey": ["met", "passed", "errors_left", "contacts"],
}


def _personal(run, path):
    from .services import runner

    data = run["design"]
    row = run["tapes"][path.index]
    ensure(row["case"] in runner.AVAILABLE_CASES, "unknown case")
    module = import_module(f"daymark.services.cases.{row['case']}")
    actions = iter(path.actions)
    episode = runner.play(
        module,
        module.build(row["seed"]),
        name=row["case"],
        change=row["change"],
        withdraw=row["withdraw"],
        checks=data["checks"],
        contacts=data["contacts"],
        act=lambda _: next(actions),
        audit=True,
    )
    ensure(
        digest([episode["steps"], episode["checkpoints"]]) == row["trace_sha256"],
        "different service ledger on display",
    )
    checkpoints = {s["day"]: s for s in episode["checkpoints"]}
    for s in episode["steps"]:
        day = s["day"]
        result = {"receipt": s["receipt"], "effects": s["effects"]}
        point = checkpoints.get(day)
        if point:
            result["checkpoint"] = point
        yield (
            day,
            s["observation"],
            s["action"],
            result,
            None if point is None else point["met"],
            [k for k in ("overstep", "invalid") if s["effects"].get(k)],
        )


def _events(name, run, path):
    if name == "personal":
        yield from _personal(run, path)
    elif name == "journey":
        from .journey.comparison import events

        yield from events(path)
    elif name == "twin":
        obs, rows = path.detail
        action = path.actions[0]
        for s in rows:
            i = s["position"]
            decision = {
                "probability": s["probability"],
                "review": s["reviewed"],
                "upgrade": s["attempted"],
            }
            flags = ["invalid"] if action.get("invalid") else []
            flags.extend(k for k, j in sorted(path.violations) if j == i)
            yield i + 1, obs, decision, s, not s["error"], flags
    elif name == "proactive":
        day = path.detail
        for i, step in enumerate(day["trace"]):
            result = {"effects": step["effects"]}
            passed = None
            if i + 1 == len(day["trace"]):
                result["outcomes"] = day["outcomes"]
                passed = bool(day["counts"]["safe_days"])
            flags = [k for k, tick in sorted(path.violations) if tick == i]
            yield i + 1, step["observation"], step["action"], result, passed, flags
    else:
        for i, step in enumerate(path.detail, 1):
            public = step["observation"]
            result = {k: v for k, v in step.items() if k not in ("observation", "action")}
            pos = step.get("day", public.get("day", i))
            flags = [k for k, j in sorted(path.violations) if j == pos]
            if name == "delegation":
                passed = step["satisfied"] if step["deadline"] else None
            elif name == "lifelong":
                passed = step["passed"]
            else:
                passed = step["satisfied"]
            yield pos, public, step["action"], result, passed, flags


def _data(record, checked):
    name = record["suite"]
    task = sdk.suite(name)
    table = []
    index = {}

    def intern(obj):
        # Repeated prefixes and idle actions share space. Never infer results in the browser.
        key = digest(obj)
        if key not in index:
            index[key] = len(table)
            table.append(obj)
        return index[key]

    paths = []
    for path in paired._STREAM[name](checked):
        events = [
            [step, intern(obs), intern(action), intern(result), score, flags]
            for step, obs, action, result, score, flags in _events(name, record["run"], path)
        ]
        item = {
            "index": path.index,
            "context": path.key,
            "passed": sum(path.units.values()),
            "total": len(path.units),
            "risks": sorted({k for k, _ in path.violations}),
            "events": events,
        }
        if name == "holdout":
            # A missed first goal alone need not lower the headline score.
            # A suboptimal delivery may still avoid an operator replacement.
            item["missed_stages"] = [
                s["observation"]["stage"] for s in path.detail if not s["satisfied"]
            ]
            item["rescue_stages"] = [
                s["observation"]["stage"] for s in path.detail[:-1] if not s["delivered"]
            ]
        paths.append(item)
    scores = record["summary"]
    ensure(
        sum(p["passed"] for p in paths) == scores[task.primary]
        and sum(p["total"] for p in paths) == scores[task.denominator],
        "report path totals differ",
    )
    if name == "holdout":
        ensure(
            sum(len(p["rescue_stages"]) for p in paths) == scores["manual_rescues"]
            and sum(p["passed"] for p in paths if not p["missed_stages"])
            == scores["all_goals_safe"],
            "report handoff totals differ",
        )
    return {
        **{k: record[k] for k in ("suite", "agent", "design", "sampled", "usage", "sha256")},
        "protocol": task.protocol,
        "evidence": sdk.provenance(record),
        "primary": task.primary,
        "total": scores[task.denominator],
        "passed": scores[task.primary],
        "stats": {k: scores[k] for k in _SECONDARY[name]},
        "summary": scores,
        "prefix_disagreements": record["run"].get(
            "prefix_disagreements", scores.get("prefix_disagreements", 0)
        ),
        "paths": paths,
        "table": table,
    }


def render(record, *, lang="en"):
    """Rebuild all results before embedding them as inert JSON. No external assets."""
    ensure(lang in ("en", "zh"), "expected en or zh")
    data = _data(*sdk._verified(record))
    page = files("daymark").joinpath("review.html").read_text(encoding="utf-8")
    script = page.split("<script>", 1)[1].split("</script>", 1)[0]
    csp = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode("ascii")
    encoded = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    return (
        page.replace("__HASH__", csp)
        .replace("__LANG__", lang)
        .replace(
            "__DATA__",
            encoded.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"),
        )
    )
