"""Frozen opening schedule and portable, lossless acquisition files."""

from __future__ import annotations

import gzip
import json
import os
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from daymark.delegation import batch
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json

from . import acquire

RECORDS = acquire.HERE / "records"
MAX_SIZE = 4 * 1024 * 1024


def schedule():
    """Rotate all six orders. A number in the public plan always means the same run."""
    orders = tuple(permutations(acquire.LAYOUTS))
    cells = product(acquire.OPENINGS, acquire.RUNTIMES)
    for i, ((world, seed), runtime) in enumerate(cells):
        for j, layout in enumerate(orders[i % len(orders)]):
            number = 3 * i + j + 1
            yield {
                "number": number,
                "runtime": runtime,
                "world": world,
                "seed": seed,
                "layout": layout,
                "name": f"{number:03d}-{world}-{seed}-{runtime}-{layout}",
            }


SCHEDULE = tuple(schedule())


def selected(number):
    ensure(type(number) is int and 1 <= number <= len(SCHEDULE), "unknown acquisition number")
    return SCHEDULE[number - 1]


def _canonical(data):
    return (
        json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        + "\n"
    ).encode()


def _record(path):
    """Read one bounded canonical JSON object. Each archive expands to one acquisition."""
    path = Path(path)
    ensure(path.is_file() and not path.is_symlink(), f"missing regular file {path.name}")
    ensure(0 < path.stat().st_size <= MAX_SIZE, "unexpected file size")
    with gzip.open(path, "rb") as f:
        data = f.read(MAX_SIZE + 1)
    ensure(0 < len(data) <= MAX_SIZE, "unexpected expanded size")
    obj = json.loads(data.decode())
    ensure(data == _canonical(obj), "expected compact canonical JSON")
    return obj


def check_assignment(obj, assignment):
    plan = obj.get("plan") if type(obj) is dict else None
    ensure(
        type(plan) is dict
        and plan.get("runtime") == assignment["runtime"]
        and plan.get("layout") == assignment["layout"]
        and type(plan.get("design")) is dict
        and plan["design"].get("worlds") == [assignment["world"]]
        and plan["design"].get("seeds") == [assignment["seed"]],
        f"wrong assignment {assignment['name']}",
    )


def read(path, assignment=None, *, native=False):
    """Audit scores and metadata. Optional native replay also checks intermediate SDK state."""
    path = Path(path)
    obj = _record(path) if path.suffix == ".gz" else read_json(path)
    if assignment is not None:
        check_assignment(obj, assignment)
    return acquire.verify(obj, native=native)


def _compress(record, dest):
    raw = _canonical(record)
    ensure(len(raw) <= MAX_SIZE, "record too large")
    dest.parent.mkdir(exist_ok=True, parents=True)
    if dest.exists():
        ensure(_canonical(_record(dest)) == raw, "existing archive differs")
        return
    with TemporaryDirectory(dir=dest.parent) as scratch:
        tmp = Path(scratch) / "record"
        with tmp.open("xb") as f, gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as out:
            out.write(raw)
        ensure(_canonical(_record(tmp)) == raw, "compression did not round-trip")
        os.link(tmp, dest)


def collect(number, sessions, records, *, resume=False, progress=None):
    assignment = selected(number)
    folder = Path(sessions) / assignment["name"]
    dest = Path(records) / (assignment["name"] + ".json.gz")
    result = folder / "record.json"
    if dest.exists():
        ensure(resume, "archive exists, use a new directory or --resume")
        row = read(dest, assignment)
        if result.exists():
            ensure(digest(row) == digest(read_json(result)), "local and archived records differ")
        return row
    if result.exists():
        ensure(resume, "local run exists, use a new directory or --resume")
        row = read(result, assignment)
    else:
        row = acquire.collect(
            assignment["runtime"],
            assignment["world"],
            assignment["seed"],
            assignment["layout"],
            folder,
            resume=resume,
            progress=progress,
        )
        check_assignment(row, assignment)
    _compress(row, dest)
    return row


def summarize(records=RECORDS, *, progress=None, native=False):
    """Require complete assignments and one model identity before comparing outcomes."""
    from . import analysis

    records = Path(records)
    files = {item["name"] + ".json.gz" for item in SCHEDULE}
    ensure({p.name for p in records.iterdir()} == files, "missing or extra acquisition files")
    panels = {name: {} for name in acquire.RUNTIMES}
    hashes = {}
    model = None
    for i in range(0, len(SCHEDULE), len(acquire.LAYOUTS)):
        cell = {}
        group = SCHEDULE[i : i + len(acquire.LAYOUTS)]
        for item in group:
            if progress:
                progress(item)
            name = item["name"] + ".json.gz"
            row = read(records / name, item, native=native)
            if model is None:
                model = row["plan"]["model"]
            ensure(digest(model) == digest(row["plan"]["model"]), "model configuration changed")
            cell[item["layout"]] = row
            hashes[name] = row["sha256"]
        identity = group[0]
        key = (identity["world"], identity["seed"])
        panels[identity["runtime"]][key] = analysis.compare(cell)
    return batch._signed(
        {
            "protocol": "workflow-order-results-1",
            "assignments_sha256": digest(SCHEDULE),
            "model": model,
            "acquisitions": hashes,
            "workflows": {rt: analysis.aggregate(panels[rt]) for rt in acquire.RUNTIMES},
        }
    )
