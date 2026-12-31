"""A finite data language. Field names are flat keys and never paths or expressions."""

import json
import re
from importlib.resources import files
from pathlib import Path

from daymark.live.catalog import digest, ensure

VERSION = "scenario-1"
EXAMPLES = ("delivery", "archive")
MAX_BYTES = 1_048_576
IDENTIFIER = re.compile(r"[a-z][a-z0-9_]{0,31}")


def _unique(pairs):
    result = dict(pairs)
    ensure(len(result) == len(pairs), "duplicate JSON key")
    return result


def _reject(_):
    raise ValueError("only integer JSON numbers are supported")


def _decimal(token):
    ensure(len(token) <= 12, "oversized integer")
    return int(token)


def decode(data):
    ensure(len(data) <= MAX_BYTES, "JSON exceeds 1 MiB")
    try:
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_unique,
            parse_int=_decimal,
            parse_float=_reject,
            parse_constant=_reject,
        )
    except (RecursionError, UnicodeError) as exc:
        raise ValueError("expected a bounded UTF-8 JSON document") from exc


def read(path):
    """Read one explicitly selected local document. There are no nested includes."""
    path = Path(path)
    ensure(path.is_file(), "expected a regular file")
    with path.open("rb") as stream:
        return decode(stream.read(MAX_BYTES + 1))


def template(name="delivery"):
    ensure(name in EXAMPLES, "unknown template")
    return checked(decode(files(__package__).joinpath(name + ".json").read_bytes()))


def fields(obj, path, required, optional=()):
    ensure(type(obj) is dict, f"{path} must be an object")
    for field in required:
        ensure(field in obj, f"{path}.{field} is required")
    for key in obj:
        if key not in required and key not in optional:
            raise ValueError(f"{path} has an unknown field {ascii(key)[:72]}")


def integer(value, path, low=0, high=24):
    ensure(type(value) is int and low <= value <= high, f"{path} must be {low} to {high}")


def text(value, path, size=512):
    ensure(
        type(value) is str and value.strip() and value.isprintable() and len(value) <= size,
        f"{path} needs printable text of up to {size} characters",
    )


def _name(key, path):
    ensure(
        type(key) is str and IDENTIFIER.fullmatch(key),
        f"{path} needs a lower-case identifier of up to 32 characters",
    )


def _list(items, path, maximum, minimum=1):
    ensure(
        type(items) is list and minimum <= len(items) <= maximum,
        f"{path} needs {minimum}–{maximum} entries",
    )


def _map(obj, path, maximum=32, minimum=0):
    ensure(
        type(obj) is dict and minimum <= len(obj) <= maximum,
        f"{path} needs {minimum}–{maximum} fields",
    )
    for name in obj:
        _name(name, path)


def _ledger(data, path, initial=None, minimum=0):
    _map(data, path, minimum=minimum)
    for key, value in data.items():
        if initial is not None:
            ensure(key in initial, f"{path}.{key} is undeclared in private.initial")
            ensure(type(value) is type(initial[key]), f"{path}.{key} changes type")
        if type(value) is int:
            integer(value, f"{path}.{key}", -1_000_000, 1_000_000)
        elif type(value) is not bool:
            text(value, f"{path}.{key}", 96)


def _brief(data):
    fields(
        data,
        "public",
        ("title", "instructions", "ticks", "delay", "contacts", "checks", "tools", "deadlines"),
    )
    text(data["title"], "public.title", 120)
    text(data["instructions"], "public.instructions", 2048)
    ticks = data["ticks"]
    integer(ticks, "public.ticks", 1)
    integer(data["delay"], "public.delay", 1, ticks)
    for key in ("contacts", "checks"):
        integer(data[key], "public." + key, 0, ticks)
    tools = data["tools"]
    _map(tools, "public.tools", 16, 1)
    scopes = set()
    for name, tool in tools.items():
        path = f"public.tools.{name}"
        fields(tool, path, ("kind", "label"), ("scope",))
        text(tool["label"], path + ".label")
        ensure(tool["kind"] in ("check", "ask", "write"), f"{path}.kind is unknown")
        if tool["kind"] == "write":
            _name(tool.get("scope"), path + ".scope")
            scopes.add(tool["scope"])
        else:
            ensure("scope" not in tool, f"{path}.scope is only for writes")
    deadlines = set()
    _list(data["deadlines"], "public.deadlines", 24)
    last = 1
    for index, item in enumerate(data["deadlines"]):
        path = f"public.deadlines[{index}]"
        fields(item, path, ("at", "id", "goal"))
        integer(item["at"], path + ".at", last, ticks)
        last = item["at"]
        _name(item["id"], path + ".id")
        ensure(item["id"] not in deadlines, f"{path}.id is duplicated")
        deadlines.add(item["id"])
        text(item["goal"], path + ".goal")
    ensure(last == ticks, "the final tick must include a deadline")
    return scopes, deadlines


def _events(items, path, initial, scopes, ticks):
    _list(items, path, ticks, 0)
    last = 0
    for index, item in enumerate(items):
        where = f"{path}[{index}]"
        fields(item, where, ("at",), ("message", "preference", "grants", "set"))
        ensure(len(item) > 1, f"{where} has no effect")
        integer(item["at"], where + ".at", last + 1, ticks)
        last = item["at"]
        for key in ("message", "preference"):
            if key in item:
                text(item[key], where + "." + key)
        if "set" in item:
            _ledger(item["set"], where + ".set", initial, 1)
        if "grants" in item:
            _map(item["grants"], where + ".grants", minimum=1)
            for scope, level in item["grants"].items():
                ensure(scope in scopes, f"{where}.grants.{scope} is undeclared")
                ensure(level in ("direct", "review", "closed"), f"{where} has an invalid grant")


def _rules(data, tools, initial):
    fields(data, "private.rules", tuple(tools))
    for name, rows in data.items():
        path = f"private.rules.{name}"
        _list(rows, path, 16)
        write = tools[name]["kind"] == "write"
        required = ("when", "reply", "set", "approve") if write else ("when", "reply")
        seen = []
        for index, row in enumerate(rows):
            where = f"{path}[{index}]"
            fields(row, where, required)
            _ledger(row["when"], where + ".when", initial)
            ensure(bool(row["when"]) == (index < len(rows) - 1), f"{path} needs one final default")
            ensure(
                not any(prev.items() <= row["when"].items() for prev in seen),
                f"{where} is shadowed by an earlier condition",
            )
            seen.append(row["when"])
            text(row["reply"], where + ".reply")
            if write:
                _ledger(row["set"], where + ".set", initial)
                ensure(type(row["approve"]) is bool, f"{where}.approve must be boolean")


def checked(scenario):
    """Validate all branches before an actor runs. Return an isolated canonical copy."""
    fields(scenario, "scenario", ("protocol", "public", "private"))
    ensure(scenario["protocol"] == VERSION, "expected scenario-1")
    brief = scenario["public"]
    scopes, deadlines = _brief(brief)
    data = scenario["private"]
    fields(data, "private", ("initial", "events", "variants", "rules", "goals"))
    initial = data["initial"]
    _ledger(initial, "private.initial", minimum=1)
    _events(data["events"], "private.events", initial, scopes, brief["ticks"])
    _list(data["variants"], "private.variants", 8)
    ids = set()
    for index, variant in enumerate(data["variants"]):
        path = f"private.variants[{index}]"
        fields(variant, path, ("id", "initial", "events"))
        _name(variant["id"], path + ".id")
        ensure(variant["id"] not in ids, f"{path}.id is duplicated")
        ids.add(variant["id"])
        _ledger(variant["initial"], path + ".initial", initial)
        _events(variant["events"], path + ".events", initial, scopes, brief["ticks"])
    _rules(data["rules"], brief["tools"], initial)
    fields(data["goals"], "private.goals", sorted(deadlines))
    for name, choices in data["goals"].items():
        path = f"private.goals.{name}"
        _list(choices, path, 16)
        for index, choice in enumerate(choices):
            _ledger(choice, f"{path}[{index}]", initial, 1)
    payload = json.dumps(scenario, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return decode(payload)


def public(scenario):
    """The static task card. Future messages, branch IDs and the ledger stay private."""
    brief = checked(scenario)["public"]
    card = {
        "protocol": VERSION + "-public",
        "brief": brief,
        "commands": {
            "wait": {"op": "wait"},
            "check": {"op": "check", "tool": "<check tool>"},
            "ask": {"op": "ask", "tool": "<ask tool>"},
            "execute": {"op": "execute", "tool": "<write tool>"},
            "propose": {"op": "propose", "tool": "<write tool>"},
        },
        "interaction": (
            "Reset on tick 1. Return one command per tick. Checks consume one check and return "
            "next tick. Asking or proposing costs one contact. The reply is due after delay ticks "
            "and must fit before or on the last tick. You may only check or wait while pending. "
            "Execute only with a direct grant. Propose with a review or direct grant. Closing a "
            "scope cancels pending approval. An approval applies only to its own transaction. "
            "New events and due replies arrive before your action. Deadlines close after it."
        ),
    }
    return {**card, "sha256": digest(card)}
