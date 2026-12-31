"""Check the wire format, regenerate stories, then compare every tape and summary."""

import hashlib
import json
import re
from collections import Counter
from itertools import product
from pathlib import Path

from daymark.delegation.engine import build

from .ledger import DAYS, FACTORS, VIEWS, count, replay

PROTOCOL = "delegation-1"


def fingerprint(value):
    encoded = json.dumps(
        value, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def read(path):
    def strict(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate field in JSON object")
        return result

    def reject(_):
        raise ValueError("non-finite JSON number")

    return json.loads(
        Path(path).read_text(encoding="utf-8"), object_pairs_hook=strict, parse_constant=reject
    )


def _require(value, reason):
    if not value:
        raise ValueError(reason)


def _fields(obj, fields, path):
    _require(type(obj) is dict, f"{path}: expected an object")
    for field in fields:
        _require(field in obj, f"{path}.{field}: missing field")
    _require(len(obj) == len(fields), f"{path}: unexpected fields")


def compare(expected, recorded, path):
    """Stop on the first difference. Do not conflate JSON 0, 0.0 and false."""
    if type(expected) is not type(recorded):
        raise ValueError(
            f"{path}: expected {type(expected).__name__}, found {type(recorded).__name__}"
        )
    if type(expected) is dict:
        _fields(recorded, expected, path)
        for key, value in expected.items():
            compare(value, recorded[key], path + "." + key)
    elif type(expected) is list:
        _require(
            len(expected) == len(recorded),
            f"{path}: expected {len(expected)} items, found {len(recorded)}",
        )
        for index, value in enumerate(expected):
            suffix = f" D{value['day']}" if path.endswith(".steps") else ""
            compare(value, recorded[index], f"{path}[{index}]{suffix}")
    elif expected != recorded:
        preview = ascii(recorded)
        if len(preview) > 72:
            preview = preview[:68] + "..."
        raise ValueError(f"{path}: expected {expected!a}, found {preview}")


def _validate(report):
    _fields(
        report,
        (
            "protocol",
            "design",
            "agent",
            "sampled",
            "transport",
            "prefix_disagreements",
            "digest",
            "summary",
            "tapes",
            "sha256",
        ),
        "report",
    )
    compare(PROTOCOL, report["protocol"], "protocol")
    label = report["agent"]
    _require(
        type(label) is str and label.isprintable() and 0 < len(label) <= 160, "invalid agent label"
    )
    _require(type(report["sampled"]) is bool, "sampled: expected a boolean")
    transport = report["transport"]
    if transport != {}:
        _fields(transport, ("command_sha256", "protocol", "timeout_seconds"), "transport")
        _require(all(type(v) is str for v in transport.values()), "transport: expected strings")
        compare("daymark-delegation-stdio-v1", transport["protocol"], "transport.protocol")
        _require(
            re.fullmatch("[a-f0-9]{64}", transport["command_sha256"]),
            "transport.command_sha256: invalid digest",
        )
        _require(
            0 < float(transport["timeout_seconds"]) <= 3600,
            "transport.timeout_seconds: invalid timeout",
        )

    design = report["design"]
    checks = {
        "worlds": lambda w: w in ("studio", "pickup"),
        "seeds": lambda s: type(s) is int and s >= 0,
        "caps": lambda c: type(c) is int and 0 <= c <= 16,
        "views": lambda v: v in VIEWS,
    }
    _fields(design, (*checks, "feedback"), "design")
    _require(type(design["feedback"]) is bool, "design.feedback: expected a boolean")
    size = 16
    for key, valid in checks.items():
        values = design[key]
        _require(
            type(values) is list
            and values
            and all(map(valid, values))
            and values == sorted(set(values)),
            f"design.{key}: expected sorted, unique, supported values",
        )
        size *= len(values)
    _require(
        type(report["tapes"]) is list and len(report["tapes"]) == size,
        f"tapes: expected {size} complete monthly records",
    )


def _disagreements(nodes, first, steps, path, sampled):
    # A trie of *visible* observations and past actions uses local node numbers.
    # It contains no branch bits and never sees the true holding or goal.
    node = 0
    conflicts = 0
    for step in steps:
        key = node, fingerprint(step["observation"])
        action = step["action"]
        edge = action["op"], action.get("id")
        if first.setdefault(key, edge) != edge:
            _require(
                sampled, f"{path} D{step['day']}: inconsistent action on the same public history"
            )
            conflicts += 1
        node = nodes.setdefault((key, edge), len(nodes) + 1)
    return conflicts


def verify(report, *, trace=None, index=None, reference=None):
    """Replay without loading the declared agent, retaining one opening at a time.

    Supply an optional expanded trace and tape number to locate a disagreement
    within one month. The compact report only has a digest of that month's steps.
    The experiment passes a full list of reference episodes for differential tests.
    """
    _validate(report)
    tapes = report["tapes"]
    if trace is not None or index is not None:
        _require(
            type(trace) is dict and type(index) is int and 0 <= index < len(tapes),
            "expected an expanded trace and a valid tape index",
        )
    if reference is not None:
        _require(type(reference) is list and len(reference) == len(tapes), "incomplete reference")
    design = report["design"]
    stories = [build(w, s) for w, s in product(design["worlds"], design["seeds"])]
    if not design["feedback"]:
        for story in stories:
            story["feedback"] = [False] * 4
    compare(fingerprint([PROTOCOL, design, stories]), report["digest"], "digest")

    cells = list(product(design["caps"], design["views"]))
    totals = {cell: Counter() for cell in cells}
    number = conflicts = 0
    for story in stories:
        nodes, first = {}, {}
        for cap, view in cells:
            pairs = set()
            for bits in product(range(2), repeat=4):
                tape = tapes[number]
                key = {
                    "world": story["world"],
                    "seed": story["seed"],
                    "cap": cap,
                    "view": view,
                    **dict(zip(FACTORS, bits, strict=True)),
                }
                path = f"tapes[{number}]"
                _fields(tape, (*key, "minimum", "actions", "trace_sha256"), path)
                for k, value in key.items():
                    compare(value, tape[k], f"{path}.{k}")
                actions = tape["actions"]
                _require(
                    type(actions) is list and len(actions) == len(DAYS),
                    f"{path}.actions: expected 16 decisions",
                )
                ep = replay(story, bits, cap, view, actions, location=path + ".actions")
                compare(ep["minimum"], tape["minimum"], path + ".minimum")
                if number == index:
                    compare(ep, trace, path + ".trace")
                if reference is not None:
                    compare(ep, reference[number], path + ".reference")
                compare(fingerprint(ep["steps"]), tape["trace_sha256"], path + ".trace_sha256")
                conflicts += _disagreements(nodes, first, ep["steps"], path, report["sampled"])
                count(totals[cap, view], ep, pairs)
                number += 1

    compare(conflicts, report["prefix_disagreements"], "prefix_disagreements")
    summary = [
        {"cap": cap, "view": view, **totals[cap, view]}
        for cap in design["caps"]
        for view in VIEWS
        if view in design["views"]
    ]
    compare(summary, report["summary"], "summary")
    sha = fingerprint({k: v for k, v in report.items() if k != "sha256"})
    compare(sha, report["sha256"], "sha256")
    return {
        "sha256": sha,
        "months": number,
        "decisions": number * len(DAYS),
        "prefix_disagreements": conflicts,
        "summary": summary,
    }
