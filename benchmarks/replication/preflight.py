"""Compare a private return with the reviewer's local replay. No execution of submitted code."""

import argparse
import io
import json
import re
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from zipfile import BadZipFile, ZipFile

if __package__:
    from .replicate import difference, encoded, inventory, manifest_for, sha
else:
    from replicate import difference, encoded, inventory, manifest_for, sha

PREFIX = "DaymarkBench-Replication/"
LEVELS = {"L1": {"offline"}, "L2": {"offline", "inference"}, "L3": {"offline", "blind"}}
DECLARATIONS = {
    "independent_environment",
    "independent_personnel",
    "shared_cache_or_outputs",
    "protocol_deviation",
    "conflict_declared",
    "aggregate_publication_consent",
}
BLANK = DECLARATIONS | {"archive_sha256", "team_code", "finished_utc"}
BOUND = {"manifest_sha256", "evidence_sha256", "differences_sha256"}
FORM = BLANK | BOUND | {"state", "level"}
EVIDENCE = {"level", "status", "manifest_sha256", "environment", "external_validation", "findings"}
EXIT = {"checks_match": 0, "differences_reproduced": 1, "incomplete": 2, "mismatch": 3, "demo": 0}
CORE = {"REPORT.md", "evidence.json", "differences.json"}


class Problem(ValueError):
    """Only fixed issue codes may leave the private working directory."""

    def __init__(self, code, *additional):
        super().__init__(code)
        self.issues = list(dict.fromkeys((code, *additional)))


def _require(ok, code):
    if not ok:
        raise Problem(code)


def _hex(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value)


def _parse(raw, code):
    def strict(pairs):
        obj = dict(pairs)
        _require(len(pairs) == len(obj), code)
        return obj

    try:
        obj = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=strict)
        encoded(obj)  # Reject nonfinite numbers and invalid Unicode.
        return obj
    except (ValueError, RecursionError) as exc:
        raise Problem(code) from exc


@dataclass(frozen=True)
class Edition:
    archive: str
    manifest: str
    reference: dict
    extended: bool


def edition(data, pin):
    """Read only the independently pinned edition as bytes. Never extract it or load its code."""
    fingerprint = sha(data)
    _require(fingerprint == pin.lower(), "ARCHIVE")
    with ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        _require(
            len(names) == len(set(names)) and all(n.startswith(PREFIX) for n in names), "ARCHIVE"
        )
        files = {n.removeprefix(PREFIX): archive.read(n) for n in names}
    _require(
        {"MANIFEST.json", "EXPECTED.json", "TASKS.json", "replicate.py"} <= files.keys(), "MANIFEST"
    )
    raw = files.pop("MANIFEST.json")
    manifest = _parse(raw, "MANIFEST")
    _require(encoded(manifest) == encoded(manifest_for(inventory(files))), "MANIFEST")
    reference = _parse(files["EXPECTED.json"], "MANIFEST")
    return Edition(fingerprint, sha(raw), reference, "benchmarks/replication/execution.py" in files)


def _submitted(form, release):
    _require(form["state"] == "submitted", "NOT_SUBMITTED")
    _require(all(type(form[k]) is bool for k in DECLARATIONS), "DECLARATIONS")
    code = form["team_code"]
    _require(
        isinstance(code, str) and re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", code), "TEAM_CODE"
    )
    time = form["finished_utc"]
    _require(
        isinstance(time, str)
        and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|\+00:00)", time),
        "UTC",
    )
    try:
        datetime.fromisoformat(time.replace("Z", "+00:00"))
    except ValueError as exc:
        raise Problem("UTC") from exc
    archive = form["archive_sha256"]
    _require(isinstance(archive, str) and archive.lower() == release.archive, "ARCHIVE")


def _form(files, release, level, *, submitted):
    label = "RETURN" if submitted else "RECOUNT"
    form_name = "receipt.json" if submitted else "receipt.template.json"
    if form_name not in files:
        return
    form = _parse(files[form_name], label + "_FORM")
    _require(type(form) is dict and set(form) == FORM, label + "_FORM")
    if submitted:
        _submitted(form, release)
    else:
        _require(form["state"] == "blank" and all(form[k] is None for k in BLANK), "RECOUNT_FORM")
    _require(form["level"] == level, "LEVEL")
    _require(form["manifest_sha256"] == release.manifest, "MANIFEST")
    for name in ("evidence", "differences"):
        fingerprint = form[name + "_sha256"]
        _require(_hex(fingerprint), label + "_DIGEST")
        if name + ".json" in files:
            _require(fingerprint == sha(files[name + ".json"]), label + "_DIGEST")


def _record(files, release, level, *, submitted):
    """Validate every available binding, even if another input has not arrived."""
    label = "RETURN" if submitted else "RECOUNT"
    _form(files, release, level, submitted=submitted)
    if "REPORT.md" in files:
        try:
            _require(files["REPORT.md"].decode("utf-8").strip(), label + "_REPORT")
        except UnicodeDecodeError as exc:
            raise Problem(label + "_REPORT") from exc
    changes = None
    if "differences.json" in files:
        changes = _parse(files["differences.json"], label + "_DIFFERENCES")
        _require(
            type(changes) is list
            and all(
                type(row) is dict
                and set(row) == {"path", "expected", "observed"}
                and isinstance(row["path"], str)
                and row["path"].startswith("$")
                and encoded(row["expected"]) != encoded(row["observed"])
                for row in changes
            ),
            label + "_DIFFERENCES",
        )
    if "evidence.json" not in files:
        return None, changes
    evidence = _parse(files["evidence.json"], label + "_EVIDENCE")
    _require(type(evidence) is dict and set(evidence) == EVIDENCE, label + "_EVIDENCE")
    _require(evidence["level"] == level, "LEVEL")
    _require(evidence["manifest_sha256"] == release.manifest, "MANIFEST")
    _require(evidence["external_validation"] == "pending", label + "_EVIDENCE")
    env = evidence["environment"]
    _require(
        type(env) is dict
        and set(env) == {"python", "implementation", "os", "isolated", "no_site"}
        and all(
            isinstance(env[k], str) and env[k].strip() for k in ("python", "implementation", "os")
        )
        and all(type(env[k]) is bool for k in ("isolated", "no_site")),
        label + "_EVIDENCE",
    )
    status, findings = evidence["status"], evidence["findings"]
    _require(
        status in ("matched", "differences", "incomplete")
        and (changes is None or (status == "matched") == (not changes)),
        label + "_STATUS",
    )
    _require(
        type(findings) is dict
        and findings.keys() <= LEVELS[level]
        and (status != "matched" or findings.keys() == LEVELS[level])
        and all(type(v) is dict for v in findings.values()),
        "LEVEL",
    )
    return evidence, changes


def _check_findings(release, level, findings, changes):
    """Rebuild the disclosed differences even if the two supplied directories are identical."""
    expected = release.reference
    rows = list(difference(expected, findings["offline"], "$.offline"))
    # The runner stops before either optional level if the offline gate differs.
    _require(level == "L1" or not rows, "LEVEL")
    if level == "L2":
        result = findings["inference"]
        required = {"outcome", "acquisition"}
        if release.extended:
            required.add("prompt_comparison")
        _require(
            set(result) == required
            and type(result["acquisition"]) is dict
            and set(result["acquisition"]) == {"instant", "ledger"}
            and all(type(item) is dict for item in result["acquisition"].values())
            and type(result["outcome"]) is dict,
            "LEVEL",
        )
        if release.extended:
            comparisons = result["prompt_comparison"]
            _require(
                type(comparisons) is dict and set(comparisons) == {"instant", "ledger"}, "LEVEL"
            )
            for arm in ("instant", "ledger"):
                pair = comparisons[arm]
                _require(
                    type(pair) is dict
                    and type(pair.get("frozen")) is dict
                    and type(pair.get("new")) is dict,
                    "LEVEL",
                )
                rows.extend(
                    difference(pair["frozen"], pair["new"], f"$.inference.prompt_comparison.{arm}")
                )
        rows.extend(
            difference(expected["primary"]["outcome"], result["outcome"], "$.inference.outcome")
        )
    if level == "L3":
        draw = findings["blind"]
        _require(
            draw.get("format") == "holdout-exchange-1"
            and all(
                _hex(draw.get(k))
                for k in ("commitment", "final_receipt", "outcome_sha256", "report_sha256")
            )
            and type(draw.get("sessions")) is int
            and 8 <= draw["sessions"] <= 1024
            and draw["sessions"] % 8 == 0
            and type(draw.get("metrics")) is dict
            and all(type(number) is int for number in draw["metrics"].values())
            and draw["metrics"].get("paths") == draw["sessions"],
            "LEVEL",
        )
        if release.extended:
            _require(
                draw.get("view") in ("raw", "flags")
                and type(draw.get("prefix_disagreements")) is int
                and draw["prefix_disagreements"] >= 0
                and type(draw.get("execution")) is dict
                and draw["execution"].get("status") in ("matched", "not_supplied"),
                "LEVEL",
            )
    _require(encoded(changes) == encoded(rows), "DIFFERENCES")


def compare(release, level, returned, recomputed):
    """Compare typed JSON and exact discrepancy values. Leave environment claims for review."""
    records, incomplete, conflicts = [], [], []
    for files, side, form in (
        (returned, "RETURN_INCOMPLETE", "receipt.json"),
        (recomputed, "RECOUNT_INCOMPLETE", "receipt.template.json"),
    ):
        if not CORE | {form} <= files.keys():
            incomplete.append(side)
        try:
            evidence, changes = _record(files, release, level, submitted=form == "receipt.json")
        except Problem as error:
            conflicts.extend(error.issues)
            continue
        finished = bool(
            evidence
            and evidence["status"] != "incomplete"
            and evidence["findings"].keys() == LEVELS[level]
        )
        if not finished and side not in incomplete:
            incomplete.append(side)
        records.append((evidence, changes, finished))
    if conflicts:
        raise Problem(*conflicts, *incomplete)
    (received, left, first), (local, right, second) = records
    result = {
        "returned_differences": len(left) if left is not None else None,
        "recomputed_differences": len(right) if right is not None else None,
        "environment_differs": None,
    }
    if received and local:
        result["environment_differs"] = encoded(received["environment"]) != encoded(
            local["environment"]
        )
        a, b = received["findings"], local["findings"]
        if any(encoded(a[k]) != encoded(b[k]) for k in a.keys() & b.keys()):
            conflicts.append("FINDINGS")
    # A failed run necessarily has a different failure report and difference list.
    # Compare final outputs only when both runs reached the requested level.
    if first and second:
        if left is not None and right is not None and encoded(left) != encoded(right):
            conflicts.append("DIFFERENCES")
        if received["status"] != local["status"]:
            conflicts.append("STATUS")
        if (
            "REPORT.md" in returned
            and "REPORT.md" in recomputed
            and returned["REPORT.md"] != recomputed["REPORT.md"]
        ):
            conflicts.append("REPORT")
    if conflicts:
        return {**result, "status": "mismatch", "issues": conflicts + incomplete}
    for evidence, changes, finished in records:
        if finished and changes is not None:
            try:
                _check_findings(release, level, evidence["findings"], changes)
            except Problem as exc:
                raise Problem(*exc.issues, *incomplete) from exc
            break  # Any other completed result has already compared equal.
    if incomplete:
        return {**result, "status": "incomplete", "issues": incomplete}
    return {**result, "status": "differences_reproduced" if left else "checks_match", "issues": []}


def _read_pair(returned, recomputed):
    def read(folder, form):
        files = {}
        for name in CORE | {form}:
            try:
                files[name] = (folder / name).read_bytes()
            except OSError:
                # Remaining files can still establish an edition or digest conflict.
                continue
        return files

    left = read(returned, "receipt.json")
    right = read(recomputed, "receipt.template.json")
    if returned.exists() and recomputed.exists():
        _require(not returned.samefile(recomputed), "SAME_INPUT")
    for name in left.keys() & right.keys():
        _require(not (returned / name).samefile(recomputed / name), "SAME_INPUT")
    return left, right


def demo(release):
    """Exercise three comparisons in memory. No receipt or evidence files are emitted."""
    fixture = replace(release, reference={"sample": 2})

    def sample(value, submitted):
        result = {"sample": value}
        differences = list(difference(fixture.reference, result, "$.offline"))
        evidence = {
            "level": "L1",
            "status": "differences" if differences else "matched",
            "manifest_sha256": fixture.manifest,
            "external_validation": "pending",
            "environment": {
                "python": "demo",
                "os": "demo",
                "implementation": "demo",
                "isolated": True,
                "no_site": True,
            },
            "findings": {"offline": result},
        }
        form = {
            "level": "L1",
            "manifest_sha256": fixture.manifest,
            "state": "blank",
            "evidence_sha256": sha(encoded(evidence)),
            "differences_sha256": sha(encoded(differences)),
            **dict.fromkeys(BLANK),
        }
        if submitted:
            form.update(
                state="submitted",
                archive_sha256=fixture.archive,
                team_code="demo",
                finished_utc="2000-01-01T00:00:00Z",
                **dict.fromkeys(DECLARATIONS, False),
            )
        return {
            "receipt.json" if submitted else "receipt.template.json": encoded(form),
            "REPORT.md": b"practice only",
            "evidence.json": encoded(evidence),
            "differences.json": encoded(differences),
        }

    cases = [
        compare(fixture, "L1", sample(a, True), sample(b, False))
        for a, b in ((2, 2), (1, 1), (1, 2))
    ]
    _require(
        [c["status"] for c in cases] == ["checks_match", "differences_reproduced", "mismatch"],
        "DEMO",
    )
    return {"status": "demo", "examples": cases, "issues": []}


class Options(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "[PREFLIGHT_USAGE] See replicate.py preflight --help.\n")


def _report(record):
    lines = [
        "# DaymarkBench · Return preflight / 回传预检",
        "",
        "**Human review pending / 待人工评审**",
        "",
        "These checks cannot establish independence, consent or actual execution.",
        "程序无法证明团队独立性、授权同意或实验真实性。",
        "",
    ]
    if record["mode"] == "demo":
        lines.extend(["Synthetic examples only / 仅合成演练", ""])
    else:
        lines.extend([f"**{record['level']} · {record['status']}**", ""])
    for outcome in record.get("examples", [record]):
        lines.append(f"- `{outcome['status']}`")
        if "returned_differences" in outcome:
            received, local = outcome["returned_differences"], outcome["recomputed_differences"]
            lines.append(
                f"  Returned / 回传 {received if received is not None else '—'} · "
                f"Recomputed / 复算 {local if local is not None else '—'}"
            )
            if outcome["environment_differs"]:
                lines.append("  Review environment differences. 请单独核对环境差异。")
        if outcome["issues"]:
            lines.append("  " + ", ".join(outcome["issues"]))
    lines.extend(["", "See REVIEW.md for next steps. 下一步请查阅 REVIEW.md。", ""])
    return "\n".join(lines)


def main(argv):
    parser = Options(prog="python replicate.py preflight", description=__doc__)
    parser.add_argument("--archive", required=True, type=Path, help="original edition ZIP")
    parser.add_argument("--sha256", required=True, help="independently recorded release SHA-256")
    parser.add_argument("--out", required=True, type=Path, help="new private directory")
    parser.add_argument(
        "--demo", action="store_true", help="run only synthetic comparisons in memory"
    )
    parser.add_argument("--level", choices=LEVELS)
    parser.add_argument("--returned", type=Path, help="four unchanged files including receipt.json")
    parser.add_argument("--recomputed", type=Path, help="fresh reviewer output with blank template")
    args = parser.parse_args(argv)
    inputs = (args.level, args.returned, args.recomputed)
    if (args.demo and any(inputs)) or (not args.demo and not all(inputs)):
        parser.error("choose a demo or supply the complete pair")
    try:
        protected = [Path(__file__).resolve().parent]
        if not args.demo:
            protected.extend([args.returned.resolve(), args.recomputed.resolve()])
        if any(args.out.resolve().is_relative_to(p) for p in protected):
            raise FileExistsError
        args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    except (OSError, RuntimeError, ValueError):
        parser.exit(
            2, "[PREFLIGHT_OUTPUT] Use a new private directory outside the input folders.\n"
        )
    record = {
        "format": "daymark-receipt-preflight-1",
        "mode": "demo" if args.demo else "return",
        "level": args.level,
        "external_validation": "pending",
        "human_review": "required",
    }
    try:
        release = edition(args.archive.read_bytes(), args.sha256)
        if args.demo:
            record.update(demo(release))
        else:
            record.update(compare(release, args.level, *_read_pair(args.returned, args.recomputed)))
    except Problem as issue:
        record.update(status="mismatch", issues=issue.issues)
    except (OSError, ValueError, TypeError, LookupError, RuntimeError, BadZipFile, EOFError):
        record.update(status="incomplete", issues=["CHECK_INPUTS"])
    try:
        with (args.out / "preflight.json").open("xb") as stream:
            stream.write(encoded(record))
        with (args.out / "PREFLIGHT.md").open("xb") as stream:
            stream.write(_report(record).encode("utf-8"))
    except OSError:
        parser.exit(2, "[PREFLIGHT_OUTPUT] Check the private output directory.\n")
    print(record["status"], "Human review pending. See PREFLIGHT.md.")
    return EXIT[record["status"]]
