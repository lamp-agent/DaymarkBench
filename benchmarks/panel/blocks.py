"""Run or replay the CPU GGUF panel with separately audited 128-token prefix reuse."""

import argparse
import json
import sqlite3
import sys
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import block_audit, gguf, identity, recording
from .block_audit import verify
from .block_inference import Scorer
from .decisions import LAYOUTS, compact

DB = "blocks.sqlite3"


@contextmanager
def _journal(folder, header):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ensure(
        not folder.is_symlink()
        and all(
            path.name in (DB, DB + "-journal") and path.is_file() and not path.is_symlink()
            for path in folder.iterdir()
        ),
        "use a dedicated cache for this condition",
    )
    with closing(sqlite3.connect(folder / DB, timeout=0)) as db:
        # Keep one writer across commits. A process exit releases the lock.
        db.execute("PRAGMA locking_mode=EXCLUSIVE")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN EXCLUSIVE")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        ensure(not tables or tables == {"calls", "tail"}, "not a CPU checkpoint database")
        db.execute(
            "CREATE TABLE IF NOT EXISTS calls (seq INTEGER PRIMARY KEY, data TEXT, sha TEXT)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS tail (seq INTEGER PRIMARY KEY, sha TEXT)")
        data = db.execute("SELECT data,sha FROM calls WHERE seq=0").fetchone()
        expected = (compact(header), digest(header))
        if data is None:
            ensure(
                not db.execute("SELECT 1 FROM calls UNION ALL SELECT 1 FROM tail").fetchone(),
                "missing checkpoint header",
            )
            db.execute("INSERT INTO calls VALUES(0,?,?)", expected)
            db.execute("INSERT INTO tail VALUES(0,?)", (expected[1],))
        else:
            ensure(data == expected, "cache belongs to a different condition or implementation")
        db.commit()
        yield db


class Acquisition:
    """One transaction for each first response, its exact duration and its receipt."""

    def __init__(self, db, header, scorer):
        self.db, self.scorer = db, scorer
        self.identity = header["condition_sha256"]
        self.chain = digest(header)
        self.rows, self.events = [], []
        self.trace = block_audit.Trace()
        self.index = 0
        for seq, data, checksum in db.execute(
            "SELECT seq,data,sha FROM calls WHERE seq!=0 ORDER BY seq"
        ):
            pair = json.loads(data)
            ensure(
                seq == len(self.rows) + 1
                and type(pair) is list
                and len(pair) == 2
                and data == compact(pair)
                and checksum == digest([self.chain, pair]),
                "damaged CPU checkpoint",
            )
            row, event = pair
            self.trace.append(row, event)
            self.rows.append(row)
            self.events.append(event)
            self.chain = checksum
        ensure(
            db.execute("SELECT seq,sha FROM tail").fetchall() == [(len(self.rows), self.chain)],
            "damaged CPU checkpoint tail",
        )

    def __call__(self, system, user):
        key = digest([self.identity, system, user])
        if self.index < len(self.rows):
            row = self.rows[self.index]
            ensure(row[0] == key, "different prompt at resume")
        else:
            row, event = self.scorer.score(key, system, user, self.trace.native)
            ensure(row[0] == key, "different prompt in CPU response")
            self.trace.append(row, event)
            pair = [row, event]
            checksum = digest([self.chain, pair])
            with self.db:
                self.db.execute(
                    "INSERT INTO calls VALUES(?,?,?)", (self.index + 1, compact(pair), checksum)
                )
                self.db.execute("UPDATE tail SET seq=?,sha=?", (self.index + 1, checksum))
            self.chain = checksum
            self.rows.append(row)
            self.events.append(event)
            if event["fallback"]:
                print("Truncation unavailable. Continuing with full inputs.", flush=True)
        self.index += 1
        return row[1], row[2], row[3]


def run(tag, root, *, cache, layout="forward"):
    """Return an ordinary panel archive and its separate execution receipt."""
    design = recording.design("layout", "ledger", layout)
    identity.check_sources()
    path, checkpoint = gguf.validate(tag, root)
    meta = identity._gguf(checkpoint)
    identity.identify(meta)
    header = block_audit.header(meta, design)
    print(meta["model"], design, flush=True)
    with _journal(cache, header) as db, closing(Scorer(path, meta)) as scorer:
        acquire = Acquisition(db, header, scorer)
        print("Committed first responses:", len(acquire.rows), flush=True)
        # The frozen collector drives the same rollout and sees the same unique prompt order.
        # Its scratch timings include journal I/O and checkpoint reads, so discard those.
        with TemporaryDirectory(prefix="daymark-blocks-") as scratch:
            ordinary, _ = recording.collect(meta, design, acquire, scratch)
        ensure(acquire.index == len(acquire.rows), "unexpected trailing CPU checkpoints")
    # Restore authoritative first-call times, including those preceding an interruption.
    archive, _ = recording._build(meta, design, responses=acquire.rows)
    ensure(ordinary["run_sha256"] == archive["run_sha256"], "rollout differs on reconstruction")
    ensure(block_audit.header(meta, design) == header, "implementation changed during collection")
    return archive, block_audit.build(archive, acquire.events)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    collect = sub.add_parser("run")
    collect.add_argument("--backend", choices=["gguf"], default="gguf")
    collect.add_argument("--panel", choices=["layout"], default="layout")
    collect.add_argument("--arm", choices=["ledger"], default="ledger")
    collect.add_argument("--tag", required=True)
    collect.add_argument("--root", type=Path, required=True)
    collect.add_argument("--layout", choices=LAYOUTS, default="forward")
    collect.add_argument("--cache", type=Path, required=True)
    collect.add_argument("--out", type=Path, required=True)
    replay = sub.add_parser("replay")
    replay.add_argument("path", type=Path)
    replay.add_argument("--out", type=Path)
    for command in (collect, replay):
        command.add_argument("--audit", type=Path, help="default: block-audits/<archive name>")
        command.add_argument("--crosscheck", action="store_true")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.out:
            ensure(not args.out.exists(), "choose a new output path")
        path = args.out if args.command == "run" else args.path
        receipt = args.audit or path.parent / "block-audits" / path.name
        if args.command == "run":
            outputs = [path.resolve(), receipt.resolve()]
            cache = args.cache.resolve()
            ensure(
                not receipt.exists()
                and not outputs[0].is_relative_to(outputs[1])
                and not outputs[1].is_relative_to(outputs[0])
                and all(
                    not p.is_relative_to(cache) and not cache.is_relative_to(p) for p in outputs
                ),
                "use separate new archive and audit paths outside the cache",
            )
            archive, audit = run(args.tag, args.root, cache=args.cache, layout=args.layout)
        else:
            archive, audit = read_json(path), read_json(receipt)
        report = verify(archive, audit)
        if args.crosscheck:
            from benchmarks.crosscheck import verify as crosscheck

            crosscheck(report)
        if args.command == "run":
            write_new(receipt, audit)
            recording.save(path, archive)
        elif args.out:
            write_new(args.out, report)
        print(report["agent"], archive["usage"], audit["totals"], flush=True)
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        IndexError,
        RuntimeError,
        ImportError,
        sqlite3.Error,
    ) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
