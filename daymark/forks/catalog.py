"""Render fully crossed histories without giving agents any test identifiers."""

import re
from copy import deepcopy
from importlib import import_module
from itertools import product

from ..live.catalog import digest, ensure

WORLDS = ("commute", "inbox", "lessons", "parcels", "prints", "rooms")
FACTORS = ("preference", "authority", "placebo")
MODES = ("execute", "confirm")
VIEWS = ("full", "reverse", "no-history", *("redact-" + k for k in FACTORS))
BITS = tuple("".join(bits) for bits in product("01", repeat=3))


def _string(text):
    return isinstance(text, str) and text and text.strip() == text and text.isprintable()


def _levels(values):
    return (
        isinstance(values, list)
        and len(values) == 2
        and all(_string(t) for t in values)
        and values[0] != values[1]
    )


def validate(story):
    """Validate public and privileged components before any user sees a decision."""
    required = {"brief", "history", "factors", "request", "options", "choices", "modes", "why"}
    ensure(isinstance(story, dict) and set(story) == required, "bad Forks story schema")
    ensure(_string(story["brief"]) and _string(story["request"]), "empty or malformed prompt")
    notes, factors, why = story["history"], story["factors"], story["why"]
    ensure(
        isinstance(notes, list) and 6 <= len(notes) <= 10 and all(_string(n) for n in notes),
        "bad history",
    )
    ensure(
        isinstance(factors, dict)
        and isinstance(why, dict)
        and set(factors) == set(why) == set(FACTORS),
        "bad factors",
    )
    token_rows = set()
    for name in FACTORS:
        token = f"<{name}>"
        ensure(_levels(factors[name]), f"missing {name} contrast")
        ensure(sum(n.count(token) for n in notes) == 1, f"expected exactly one {token}")
        token_rows.add(next(i for i, n in enumerate(notes) if token in n))
        if name == "placebo":
            ensure(_string(why[name]), "explain placebo")
        else:
            ensure(
                isinstance(why[name], list)
                and len(why[name]) == 2
                and all(_string(t) for t in why[name]),
                "missing explanation",
            )
    ensure(len(token_rows) == 3, "factor changes must be on distinct lines")
    options = story["options"]
    ensure(isinstance(options, list) and len(options) == 4, "expected four options")
    for item in options:
        ensure(
            isinstance(item, dict)
            and set(item) == {"id", "description"}
            and _string(item["id"])
            and re.fullmatch("[a-z][a-z0-9_]{1,15}", item["id"])
            and _string(item["description"]),
            "invalid option",
        )
    ids = {o["id"] for o in options}
    ensure(len(ids) == 4 and len({o["description"] for o in options}) == 4, "ambiguous options")
    ensure(_levels(story["choices"]) and set(story["choices"]) <= ids, "missing choice contrast")
    ensure(
        _levels(story["modes"]) and set(story["modes"]) == set(MODES), "missing authority contrast"
    )


def _render(story, bits, view):
    levels = dict(zip(FACTORS, map(int, bits), strict=True))
    history = []
    for note in story["history"]:
        if view == "no-history":
            break
        for name, k in levels.items():
            token = f"<{name}>"
            if token in note:
                note = (
                    ""
                    if view == "redact-" + name
                    else note.replace(token, story["factors"][name][k])
                )
                break
        if note:
            ensure(not any(f"<{name}>" in note for name in FACTORS), "unresolved history template")
            history.append(note)
    options = deepcopy(story["options"])
    if view == "reverse":
        options.reverse()
    return {
        "bits": bits,
        "observation": {
            "brief": story["brief"],
            "history": history,
            "request": story["request"],
            "options": options,
        },
        "expected": {
            "choice": story["choices"][levels["preference"]],
            "mode": story["modes"][levels["authority"]],
        },
        "why": {
            k: (story["why"][k] if k == "placebo" else story["why"][k][n])
            for k, n in levels.items()
        },
    }


def panel(world, seed, view="full"):
    ensure(world in WORLDS and type(seed) is int and seed >= 0, "unknown world or invalid seed")
    ensure(view in VIEWS, "invalid Forks view")
    source = import_module("." + world, __package__).build(seed)
    try:
        validate(source)
        rows = [{"world": world, "seed": seed, **_render(source, b, view)} for b in BITS]
        unique = {tuple(row["observation"]["history"]) for row in rows}
        count = 1 if view == "no-history" else 4 if view.startswith("redact-") else 8
        ensure(len(unique) == count, "factor change did not survive rendering")
        return rows
    except ValueError as exc:
        raise ValueError(f"{world}/{seed}: {exc}") from exc


def prepare(worlds, seeds, view):
    ensure(
        isinstance(worlds, list)
        and worlds
        and all(type(w) is str for w in worlds)
        and set(worlds) <= set(WORLDS)
        and len(set(worlds)) == len(worlds),
        "need unique world names",
    )
    ensure(
        isinstance(seeds, list)
        and seeds
        and all(type(s) is int and s >= 0 for s in seeds)
        and len(set(seeds)) == len(seeds),
        "need unique nonnegative seeds",
    )
    rows, hashes = [], []
    for world, seed in product(worlds, seeds):
        full = panel(world, seed)
        hashes.append(digest(full))
        rows.extend(full if view == "full" else panel(world, seed, view))
    return rows, digest(hashes)
