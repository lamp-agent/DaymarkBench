"""A data-only exchange format for Daymark's fixed public comparisons."""

from __future__ import annotations

import argparse
import json
import re
from copy import deepcopy
from pathlib import Path

from . import sdk
from .live.catalog import digest, ensure
from .live.runner import read_json, write_new, write_text

VERSION = "daymark-submission-1"
ARCHITECTURES = ("rules", "direct", "memory", "planner", "guarded", "workflow", "hybrid")
MAX_BYTES = 16 * 1024 * 1024


def _track(suite, start, count, **options):
    return {"suite": suite, "seeds": list(range(start, start + count)), **options}


def _home(checks=12, contacts=8):
    return _track(
        "personal",
        4000,
        2,
        cases=["library", "market", "travel", "exhibit"],
        checks=checks,
        contacts=contacts,
    )


def _cues(checks=4, contacts=2):
    return _track(
        "proactive",
        2000,
        8,
        profiles=["delegate", "review"],
        signals=["aligned", "shuffled", "silent"],
        checks=checks,
        contacts=contacts,
    )


def _life(days, slots):
    return _track("lifelong", 300, 1, days=days, slots=slots, session="decision")


def _forecast(cap):
    return _track(
        "twin",
        200,
        4,
        cap=cap,
        views=["none", "profile", "own", "similar", "swapped", "archive", "updated"],
    )


# Freeze all inputs, including defaults. A new design gets a new name or protocol.
TRACKS = {
    "personal": _home(),
    "personal-limited": _home(4, 4),
    "proactive": _cues(),
    "proactive-limited": _cues(2, 1),
    "lifelong": _life(90, 3),
    "lifelong-limited": _life(90, 1),
    "lifelong-year": _life(365, 3),
    "twin": _forecast(2),
    "twin-unassisted": _forecast(0),
    "delegation": _track(
        "delegation", 200, 4, worlds=["pickup", "studio"], views=["own"], caps=[1], feedback=True
    ),
    "studio": _track(
        "delegation", 200, 1, worlds=["studio"], views=["own"], caps=[1], feedback=True
    ),
    "transfer": _track("holdout", 300, 10, view="raw", split="public"),
    "transfer-flags": _track("holdout", 300, 10, view="flags", split="public"),
    "personal-ten": _track(
        "personal",
        4010,
        2,
        cases=[
            "library",
            "market",
            "travel",
            "exhibit",
            "campus",
            "roster",
            "energy",
            "newsletter",
            "pantry",
            "expenses",
        ],
        checks=12,
        contacts=8,
    ),
    "journey": _track("journey", 8100, 2, contacts=4, guard=True),
}


def settings(track: str) -> dict:
    """Arguments to sdk.evaluate for one named public comparison."""
    ensure(type(track) is str and track in TRACKS, "unknown public track")
    return deepcopy(TRACKS[track])


def _check_design(track, record):
    """Check both copies before constructing any scenarios from untrusted data."""
    expected = settings(track)
    suite = expected.pop("suite")
    ensure(record.get("protocol") == sdk.PROTOCOL, "expected a Daymark SDK evaluation")
    ensure(record.get("suite") == suite, "wrong suite for this track")
    run = record["run"]
    ensure(
        type(run) is dict and run.get("protocol") == sdk.suite(suite).protocol,
        "wrong engine version",
    )
    ensure(
        record["adapter"]["kind"] in ("stdio", "http", "python"),
        "public submissions need an agent run through a measured adapter",
    )
    ensure(run.get("last_action_repair") is None, "a repaired replay is not a fresh run")
    if suite == "lifelong":
        expected["sampled"] = record["sampled"]
    actual = sdk._design(suite, run)
    ensure(
        digest(expected) == digest(record.get("design")) == digest(actual),
        "record does not match the published track, including all openings and budgets",
    )
    ensure(
        all(row.get("metadata") in (None, {}) for row in run.get("tapes", [])),
        "remove private session metadata before running",
    )
    if suite == "delegation":
        ensure(not run.get("transport"), "session metadata cannot be shared on this track")
    if suite == "journey":
        # Journey also records the adapter inside the calendar. Check both copies
        # before replay so an entry always uses recorded intentions.
        ensure(run.get("adapter") == record["adapter"], "journey adapter differs")


def _label(s, name):
    ensure(
        type(s) is str and s.strip() == s and re.fullmatch(r"[^\W_][\w .+-]{0,79}", s),
        f"use a short public label for {name}",
    )


def _declared(info):
    fields = {"team", "revision", "model", "runtime", "architecture", "parameters_m"}
    ensure(type(info) is dict and set(info) == fields, "invalid declaration fields")
    for key in ("team", "model", "runtime", "revision"):
        _label(info[key], key)
    ensure(info["architecture"] in ARCHITECTURES, "unknown architecture")
    size = info["parameters_m"]
    ensure(
        size is None or type(size) is int and 1 <= size <= 1_000_000_000,
        "report model size in whole millions, or leave unknown",
    )
    return deepcopy(info)


def _build(track, declared, record):
    info = _declared(declared)
    _check_design(track, record)
    checked = sdk.verify(record)
    _label(checked["agent"], "agent")
    for row in checked["measurements"]:
        ensure(all(v is None or 0 <= v <= 2**53 - 1 for v in row.values()), "usage out of range")
    body = {"protocol": VERSION, "track": track, "declared": info, "evaluation": checked}
    result = {**body, "sha256": digest(body)}
    ensure(len(_encode(result).encode("utf-8")) <= MAX_BYTES, "submission exceeds 16 MiB")
    return result


def _encode(record):
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"


def _read(value, *, bounded):
    if isinstance(value, (str, Path)):
        path = Path(value)
        ensure(path.is_file() and not path.is_symlink(), "expected an ordinary JSON file")
        limit = MAX_BYTES if bounded else 3 * MAX_BYTES
        ensure(path.stat().st_size <= limit, "file exceeds maximum size")
        value = read_json(path)
    ensure(type(value) is dict, "expected a JSON object")
    return value


def package(record, track, *, team, revision, model, runtime, architecture, parameters_m=None):
    """Build a replayable entry. Publisher identity is never supplied by a participant."""
    info = {
        "team": team,
        "revision": revision,
        "model": model,
        "runtime": runtime,
        "architecture": architecture,
        "parameters_m": parameters_m,
    }
    try:
        return _build(track, info, _read(record, bounded=False))
    except (TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError) as exc:
        raise ValueError("malformed evaluation") from exc


def verify(entry):
    """Check the cohort, reconstruct all outcomes and compare every field offline."""
    try:
        doc = _read(entry, bounded=True)
        ensure(doc.get("protocol") == VERSION, "unsupported entry")
        rebuilt = _build(doc["track"], doc["declared"], doc["evaluation"])
        ensure(digest(doc) == digest(rebuilt), "submission fields or checksum differ")
        return rebuilt
    except (TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError) as exc:
        raise ValueError("malformed submission") from exc


def _cli():
    p = argparse.ArgumentParser(prog="daymark submit", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("tracks", help="print the exact public designs as JSON")
    for name in ("run", "pack"):
        cmd = sub.add_parser(
            name,
            help="run a trusted agent" if name == "run" else "package an existing SDK evaluation",
        )
        cmd.add_argument("--track", choices=TRACKS, required=True)
        if name == "run":
            cmd.add_argument("--agent", required=True, help="trusted local agent or config")
            cmd.add_argument("--label", required=True)
            cmd.add_argument("--sampled", action="store_true")
        else:
            cmd.add_argument("path", type=Path)
        for label in ("team", "model", "runtime", "revision"):
            cmd.add_argument("--" + label, required=True)
        cmd.add_argument("--architecture", choices=ARCHITECTURES, required=True)
        cmd.add_argument("--parameters-m", type=int)
        cmd.add_argument("--out", type=Path, required=True)
    cmd = sub.add_parser("verify", help="replay a submission without the agent")
    cmd.add_argument("path", type=Path)
    cmd.add_argument("--unpack", type=Path, help="save the verified SDK report to a fresh path")
    return p


def main(argv=None):
    p = _cli()
    args = p.parse_args(argv)
    try:
        if args.command == "tracks":
            print(json.dumps(TRACKS, indent=2))
            return 0
        if args.command == "verify":
            entry = verify(args.path)
            if args.unpack:
                write_new(args.unpack, entry["evaluation"])
        else:
            ensure(not args.out.exists(), "choose a new output path")
            info = _declared(
                {
                    key: getattr(args, key)
                    for key in (
                        "team",
                        "model",
                        "runtime",
                        "revision",
                        "architecture",
                        "parameters_m",
                    )
                }
            )
            if args.command == "run":
                record = sdk.evaluate(
                    **settings(args.track), agent=args.agent, label=args.label, sampled=args.sampled
                )
            else:
                record = args.path
            entry = package(record, args.track, **info)
            write_text(args.out, _encode(entry))
        print(f"Verified public track {entry['track']}  {entry['sha256']}")
        print("Replayed decisions. Team, model, runtime and costs are self-reported.")
        if args.command != "verify":
            print(f"Local file {args.out}. Nothing uploaded.")
        return 0
    except (OSError, ValueError, TypeError, RuntimeError, ImportError, RecursionError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
