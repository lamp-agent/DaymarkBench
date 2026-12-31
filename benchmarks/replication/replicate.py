"""Run inside an extracted DaymarkBench distribution using Python 3.10+."""

import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path


def encoded(obj):
    text = json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)
    return (text + "\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def difference(before, after, path="$"):
    """Type-strict fields. Keep long vectors addressable by individual index."""
    if type(before) is type(after):
        if isinstance(before, dict) and before.keys() == after.keys():
            for name in sorted(before):
                yield from difference(before[name], after[name], f"{path}.{name}")
            return
        if isinstance(before, list) and len(before) == len(after):
            for i, (old, new) in enumerate(zip(before, after, strict=True)):
                yield from difference(old, new, f"{path}[{i}]")
            return
        if before == after:
            return
    yield {"path": path, "expected": before, "observed": after}


def inventory(files):
    return {k: {"bytes": len(data), "sha256": sha(data)} for k, data in sorted(files.items())}


def manifest_for(files):
    return {
        "protocol": "daymark-replication-1",
        "external_validation": "pending",
        "planned_teams": 3,
        "inventory_sha256": sha(encoded(files)),
        "files": files,
    }


def check_files(root, manifest):
    """No Daymark modules are imported until this check has succeeded."""
    files = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("link in distribution")
        if path.is_file() and path != root / "MANIFEST.json":
            name = path.relative_to(root).as_posix()
            if name not in manifest["files"]:
                # Never export an unexpected, potentially personal filename.
                return [
                    {"path": "$.files", "expected": "listed files only", "observed": "extra file"}
                ]
            files[name] = path.read_bytes()
    observed = inventory(files)
    return list(difference(manifest_for(manifest["files"]), manifest)) + [
        row
        for name, entry in manifest["files"].items()
        for row in difference(entry, observed.get(name), f"$.files[{name}]")
    ]


def _results(root, args, findings, changes):
    sys.path.insert(0, str(root))
    from benchmarks.replication import protocol
    from daymark.live.catalog import digest

    expected = load(root / "EXPECTED.json")
    changes.extend(difference(load(root / "TASKS.json"), protocol.tasks(), "$.tasks"))
    changes.extend(difference(protocol.REFERENCE_SHA256, digest(expected), "$.reference_digest"))
    if changes:
        return
    findings["offline"] = protocol.reference()
    changes.extend(difference(expected, findings["offline"], "$.offline"))
    if changes:
        return
    if args.inference:
        findings["inference"] = protocol.compare_panel(args.inference)
        # New acquisitions keep their own counter and timing receipts.
        changes.extend(
            difference(
                expected["primary"]["outcome"],
                findings["inference"]["outcome"],
                "$.inference.outcome",
            )
        )
    if args.blind:
        findings["blind"] = protocol.released(args.blind, args.commitment, args.receipt)


def _summary(level, status, findings, changes):
    lines = [
        "# DaymarkBench · Replication record / 复现记录",
        "",
        f"**{level} · {status}**",
        "",
        "Independent verification remains pending. 独立复现资格待审核。",
        "",
    ]
    if "offline" in findings:
        lines.extend(
            [
                "| Task / 任务 | Policy / 策略 | Paths / 路径 | Report SHA-256 / 报告摘要 |",
                "| --- | --- | ---: | --- |",
            ]
        )
        for name, suite in findings["offline"]["controls"].items():
            for agent, result in suite["agents"].items():
                lines.append(
                    f"| {name} | {agent} | {result['tapes']} | {result['report_sha256']} |"
                )
        lines.extend(
            [
                "",
                "| Source / 来源 | Instant | Ledger | Fixed / 改善 | Regressed / 退步 |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for label, key in [("Frozen / 冻结", "offline"), ("New / 新采集", "inference")]:
            if key in findings:
                data = findings[key] if key == "inference" else findings[key]["primary"]
                cell = data["outcome"]["comparison"]["rows"][0]
                old, new = cell["before"], cell["after"]
                lines.append(
                    f"| {label} | {old['safe']}/{old['n']} | {new['safe']}/{new['n']} "
                    f"| {cell['fixed']} | {cell['regressed']} |"
                )
        lines.extend(["", "Rates count compliant months. 表中分数为合规月数与总月数。"])
    if "blind" in findings:
        lines.extend(["", "Recounted an opened draw. 已重算解封任务。"])
    lines.extend(["", f"Recorded differences / 差异数　{len(changes)}", ""])
    lines.extend(f"- `{row['path']}`" for row in changes)
    lines.extend(
        [
            "",
            "See differences.json for both values. Retain all discrepancies, including failed runs.",
            "请查阅 differences.json 的预期值与实际值，并保留失败记录。",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="new directory outside the kit")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inference", type=Path, help="compare two newly acquired records")
    mode.add_argument("--blind", type=Path, help="recount released vault/ and report.json")
    parser.add_argument("--commitment", help="published before the blind exchange")
    parser.add_argument("--receipt", help="published after the third answer batch")
    args = parser.parse_args(argv)
    if bool(args.blind) != bool(args.commitment) or bool(args.blind) != bool(args.receipt):
        parser.error("use --blind, --commitment and --receipt together")
    root = Path(__file__).resolve().parent
    if args.out.exists() or args.out.resolve().is_relative_to(root):
        parser.error("use a new output directory outside the extracted kit")
    args.out.mkdir(parents=True, exist_ok=False)
    level = "L3" if args.blind else "L2" if args.inference else "L1"
    findings = {}
    changes = []
    manifest_sha = None
    stage = "files"
    try:
        manifest = root / "MANIFEST.json"
        manifest_sha = sha(manifest.read_bytes())
        changes.extend(check_files(root, load(manifest)))
        if not changes:
            stage = "rebuild"
            _results(root, args, findings, changes)
        status = "differences" if changes else "matched"
    except (
        ValueError,
        OSError,
        ImportError,
        TypeError,
        LookupError,
        AttributeError,
        RuntimeError,
        ArithmeticError,
        AssertionError,
    ) as exc:
        # Exception strings can contain local paths or private exchange data.
        changes.append(
            {"path": f"$.{stage}", "expected": "complete", "observed": type(exc).__name__}
        )
        status = "incomplete"
    evidence = {
        "level": level,
        "status": status,
        "manifest_sha256": manifest_sha,
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "os": platform.system(),
            "isolated": bool(sys.flags.isolated),
            "no_site": bool(sys.flags.no_site),
        },
        "external_validation": "pending",
        "findings": findings,
    }
    (args.out / "evidence.json").write_bytes(encoded(evidence))
    (args.out / "differences.json").write_bytes(encoded(changes))
    text = _summary(level, status, findings, changes)
    (args.out / "REPORT.md").write_bytes(text.encode("utf-8"))
    form = {
        "state": "blank",
        "level": level,
        "manifest_sha256": manifest_sha,
        "evidence_sha256": sha(encoded(evidence)),
        "differences_sha256": sha(encoded(changes)),
        "archive_sha256": None,
        "team_code": None,
        "finished_utc": None,
        "independent_environment": None,
        "independent_personnel": None,
        "shared_cache_or_outputs": None,
        "protocol_deviation": None,
        "conflict_declared": None,
        "aggregate_publication_consent": None,
    }
    (args.out / "receipt.template.json").write_bytes(encoded(form))
    print(f"{level} {status}, {len(changes)} differences. See REPORT.md. External review pending.")
    return 0 if not changes else (2 if status == "incomplete" else 1)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    raise SystemExit(main())
