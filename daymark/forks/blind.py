"""Commit to a private Forks draw and score shuffled, externally answered questions."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from secrets import SystemRandom, token_hex

from ..live.catalog import digest, ensure
from ..live.runner import read_json, write_new, write_text
from . import VERSION
from .catalog import VIEWS, WORLDS, prepare
from .runner import from_answers

FORMAT = "forks-blind-v1"


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _unique(pairs):
    obj = dict(pairs)
    ensure(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def _reject(token):
    raise ValueError(f"invalid JSON number {token}")


def _parse(raw):
    return json.loads(raw, object_pairs_hook=_unique, parse_constant=_reject)


def export(directory, worlds, count, view="full"):
    """Create a fresh private draw. Only questions.jsonl goes to the respondent."""
    ensure(type(count) is int and 1 <= count <= 10000, "count must be between 1 and 10000")
    rng = SystemRandom()
    seeds = rng.sample(range(1 << 32, 1 << 53), count)
    rows, fingerprint = prepare(worlds, seeds, view)
    ids = {}
    while len(ids) < len(rows):
        ids[token_hex(16)] = None
    order = list(ids)
    while order == list(ids):
        rng.shuffle(order)
    lookup = dict(zip(ids, rows, strict=True))
    questions = "".join(
        json.dumps({"id": key, "observation": lookup[key]["observation"]}, ensure_ascii=False)
        + "\n"
        for key in order
    )
    private = {
        "format": FORMAT,
        "version": VERSION,
        "worlds": worlds,
        "seeds": seeds,
        "view": view,
        "digest": fingerprint,
        "ids": list(ids),
        "questions_sha256": _sha(questions.encode("utf-8")),
    }
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    write_new(directory / "private.json", private)
    write_text(directory / "questions.jsonl", questions)
    commitment = _sha((directory / "private.json").read_bytes())
    write_text(directory / "commitment.txt", commitment + "\n")
    return commitment


def _read_rows(raw, ids, field):
    """Require a complete bijection even for identical observations under redaction."""
    wanted = set(ids)
    values = {}
    lines = raw.decode("utf-8").removesuffix("\n").split("\n") if raw else []
    for line_no, line in enumerate(lines, 1):
        label = f"{field} line {line_no}"
        ensure(line_no <= len(ids), f"extra {label}")
        try:
            item = _parse(line)
        except ValueError as exc:
            raise ValueError(f"{label}: {exc}") from exc
        ensure(isinstance(item, dict) and set(item) == {"id", field}, f"{label}: bad envelope")
        key = item["id"]
        ensure(isinstance(key, str) and key in wanted, f"{label}: unknown ID")
        ensure(key not in values, f"{label}: duplicate ID")
        values[key] = item[field]
    ensure(len(values) == len(ids), f"missing {field} rows")
    return [values[key] for key in ids]


def open_draw(private, questions, commitment):
    raw = Path(private).read_bytes()
    ensure(_sha(raw) == commitment, "private manifest does not match prior commitment")
    draw = _parse(raw.decode("utf-8"))
    fields = {"format", "version", "worlds", "seeds", "view", "digest", "ids", "questions_sha256"}
    ensure(isinstance(draw, dict) and set(draw) == fields, "bad private manifest")
    ensure(draw["format"] == FORMAT and draw["version"] == VERSION, "wrong blind protocol")
    public = Path(questions).read_bytes()
    ensure(_sha(public) == draw["questions_sha256"], "question file differs from commitment")
    rows, fingerprint = prepare(draw["worlds"], draw["seeds"], draw["view"])
    ensure(fingerprint == draw["digest"], "dataset fingerprint mismatch")
    ids = draw["ids"]
    ensure(
        isinstance(ids, list)
        and len(rows) == len(ids)
        and all(isinstance(k, str) and re.fullmatch("[0-9a-f]{32}", k) for k in ids)
        and len(ids) == len(set(ids)),
        "invalid private ID map",
    )
    for row, observation in zip(rows, _read_rows(public, ids, "observation"), strict=True):
        ensure(observation == row["observation"], "observation does not match private ID map")
    return draw


def score(draw, commitment, answers, agent):
    ordered = _read_rows(Path(answers).read_bytes(), draw["ids"], "answer")
    return from_answers(
        draw["worlds"],
        draw["seeds"],
        draw["view"],
        agent,
        ordered,
        metadata={"blind_commitment": commitment, "answers_sha256": digest(ordered)},
    )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m daymark.forks.blind", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("prepare", help="sample private seeds and commit to a questionnaire")
    new.add_argument("--world", choices=WORLDS, action="append")
    new.add_argument("--count", type=int, default=1, help="number of private seeds per world")
    new.add_argument("--view", choices=VIEWS, default="full")
    new.add_argument("--out", type=Path, required=True, help="new private directory")
    grade = commands.add_parser("score", help="score one answer for every question")
    check = commands.add_parser("verify", help="verify the draw and optionally its scored report")
    for cmd in (grade, check):
        cmd.add_argument("--private", type=Path, required=True)
        cmd.add_argument("--questions", type=Path, required=True)
        cmd.add_argument(
            "--commitment", required=True, help="previously recorded SHA-256 hex value"
        )
        cmd.add_argument("--answers", type=Path, required=cmd is grade)
    grade.add_argument("--agent", required=True)
    grade.add_argument("--out", type=Path, required=True)
    check.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            print(export(args.out, args.world or list(WORLDS), args.count, args.view))
            return
        draw = open_draw(args.private, args.questions, args.commitment)
        if args.command == "score":
            report = score(draw, args.commitment, args.answers, args.agent)
            write_new(args.out, report)
            print(f"Scored {len(draw['ids'])} answers.")
        elif args.report is None and args.answers is None:
            print(f"Verified {len(draw['ids'])} questions against the commitment.")
        else:
            ensure(args.report and args.answers, "supply both --answers and --report")
            saved = read_json(args.report)
            rebuilt = score(draw, args.commitment, args.answers, saved["agent"])
            ensure(digest(saved) == digest(rebuilt), "report differs from imported answers")
            print("Verified the draw, answers and report.")
    except (KeyError, TypeError, ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
