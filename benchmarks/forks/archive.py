"""Pack and regrade Forks reports offline, without calling an evaluated policy.

All runs share one ordered list of worlds and seeds. In each report's own view,
each answer is 2 * the zero-based displayed option index plus 0 for execute
or 1 for confirm. An x means invalid. Rows follow the canonical panel order.

The archive checksum covers every field except archive_sha256. Each report
checksum covers the entire regenerated report, including observations, labels,
answers and scores. Checksums detect changes. They cannot prove authorship.
"""

import argparse
import hashlib
import re
from pathlib import Path

from daymark.forks import VERSION
from daymark.forks.catalog import BITS, VIEWS, prepare
from daymark.forks.runner import _report
from daymark.forks.runner import verify as verify_report
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

SCHEMA = "daymark-forks-archive/1"
_SHARED = ("version", "digest", "worlds", "seeds")
_PER_RUN = ("agent", "view", "metadata", "usage")
_MODES = ("execute", "confirm")


def _check_model(report):
    """Check the built-in model's provenance and accounting in addition to grades."""
    if report["agent"] != "model":
        return
    from daymark.forks.model import _SYSTEM

    meta, usage = report["metadata"], report["usage"]
    model = meta.get("model", "")
    ensure(
        meta.get("provider") in ("ollama", "openai")
        and model.isprintable()
        and model.strip()
        and "://" not in model,
        "bad model ID",
    )
    ensure(
        meta.get("prompt_sha256") == hashlib.sha256(_SYSTEM.encode()).hexdigest(),
        "model prompt differs",
    )
    ensure(meta.get("temperature") == "0", "bad temperature")
    expected = {"provider", "model", "prompt_sha256", "temperature", "format"}
    if meta["provider"] == "ollama":
        expected.update(("num_ctx", "num_predict", "think", "seed"))
        ensure(
            meta.get("format") in ("choice-schema", "json")
            and meta.get("think") == "false"
            and meta.get("seed") == "0"
            and meta.get("num_predict") == "160"
            and re.fullmatch("[1-9][0-9]*", meta.get("num_ctx", "")),
            "bad Ollama settings",
        )
    else:
        ensure(meta.get("format") == "json", "bad Chat Completions settings")
    ensure(set(meta) == expected, "unexpected model metadata")
    ensure(
        set(usage)
        == {"requests", "retries", "input_tokens", "output_tokens", "missing_usage", "truncated"},
        "unexpected model usage fields",
    )
    size = len(report["rows"])
    ensure(
        usage["requests"] - usage["retries"] == size
        and max(usage["retries"], usage["truncated"], usage["missing_usage"]) <= size,
        "inconsistent model usage",
    )


def _encode(row):
    answer = row["answer"]
    if answer.get("invalid"):
        return "x"
    ids = [o["id"] for o in row["observation"]["options"]]
    return str(2 * ids.index(answer["choice"]) + _MODES.index(answer["mode"]))


def _decode(row, code):
    if code == "x":
        return {"invalid": True}
    index, mode = divmod(int(code), 2)
    return {"choice": row["observation"]["options"][index]["id"], "mode": _MODES[mode]}


def pack(reports):
    """Validate each source report before dropping regenerable fields."""
    runs = []
    for source in reports:
        report = verify_report(source)
        _check_model(report)
        shared = {key: report[key] for key in _SHARED}
        if not runs:
            archive = {"schema": SCHEMA, **shared, "runs": runs}
        ensure(all(shared[k] == archive[k] for k in _SHARED), "different Forks tasks or order")
        runs.append(
            {
                **{key: report[key] for key in _PER_RUN},
                "answers": "".join(map(_encode, report["rows"])),
                "report_sha256": digest(report),
            }
        )
    ensure(runs, "no reports to pack")
    return {**archive, "archive_sha256": digest(archive)}


def unpack(archive):
    """Reconstruct reports using only the archive and the installed task generators."""
    ensure(
        isinstance(archive, dict)
        and set(archive) == {*_SHARED, "schema", "runs", "archive_sha256"}
        and archive["schema"] == SCHEMA
        and archive["version"] == VERSION,
        "unsupported Forks archive",
    )
    payload = archive.copy()
    checksum = payload.pop("archive_sha256")
    ensure(checksum == digest(payload), "archive checksum mismatch")
    runs, worlds, seeds = archive["runs"], archive["worlds"], archive["seeds"]
    ensure(isinstance(runs, list) and runs, "empty archive")
    ensure(
        isinstance(worlds, list)
        and all(isinstance(w, str) for w in worlds)
        and isinstance(seeds, list),
        "invalid task lists",
    )
    size = len(worlds) * len(seeds) * len(BITS)
    reports = []
    for entry in runs:
        ensure(
            isinstance(entry, dict)
            and set(entry) == {*_PER_RUN, "answers", "report_sha256"}
            and entry["view"] in VIEWS,
            "invalid run",
        )
        codes = entry["answers"]
        ensure(
            isinstance(codes, str) and len(codes) == size and re.fullmatch("[0-7x]+", codes),
            "bad answer codes or length",
        )
        rows, fingerprint = prepare(worlds, seeds, entry["view"])
        ensure(fingerprint == archive["digest"], "Forks dataset fingerprint mismatch")
        answers = [_decode(row, c) for row, c in zip(rows, codes, strict=True)]
        report = _report(
            worlds,
            seeds,
            entry["view"],
            entry["agent"],
            answers,
            entry["metadata"],
            entry["usage"],
            rows,
            fingerprint,
        )
        _check_model(report)
        ensure(digest(report) == entry["report_sha256"], "reconstructed report checksum mismatch")
        reports.append(report)
    return reports


verify = unpack


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    save = sub.add_parser("pack", help="compress one or more verified Forks reports")
    save.add_argument("reports", type=Path, nargs="+")
    save.add_argument("--out", type=Path, required=True, help="new archive file")
    check = sub.add_parser("verify", help="regenerate reports and check all SHA-256 digests")
    check.add_argument("archive", type=Path)
    load = sub.add_parser("unpack", help="verify and recreate reports in input order")
    load.add_argument("archive", type=Path)
    load.add_argument("--out", type=Path, required=True, help="new output directory")
    args = cli.parse_args(argv)
    try:
        if args.command == "pack":
            archive = pack(read_json(p) for p in args.reports)
            write_new(args.out, archive)
            print(f"Packed {len(archive['runs'])} reports into {args.out}")
            return
        reports = unpack(read_json(args.archive))
        if args.command == "unpack":
            args.out.mkdir(parents=True, exist_ok=False)
            for i, report in enumerate(reports):
                write_new(args.out / f"{i:03}-{report['view']}.json", report)
        print(f"Verified {len(reports)} complete Forks reports offline.")
    except (ValueError, OSError, KeyError, TypeError, IndexError, RecursionError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
