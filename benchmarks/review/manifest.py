"""Reconstruct the cross-domain transfer panel from pinned DelegationCheck files."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import source

COUNTS = Path(__file__).with_name("panel.json")
PROTOCOL = "review-panel-v1"
SOURCE = (
    "Adapted from DelegationCheck by Shiva Pochampally (2026), "
    f"https://github.com/PieLord757/delegation-check/tree/{source.REVISION} "
    "(paper https://arxiv.org/abs/2610.05532). "
    "Data licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). "
    "DaymarkBench retained the grouping fields of 96 core scenarios and counted non-ACT "
    "panel votes, ACT judgments and invalid judgments. No tool outcomes or task text included."
)
_MANIFEST = "delegationcheck_v1_0.jsonl"
HASHES = {
    _MANIFEST: "3ecc96cb79946f46afc27161c59b7a0661a545be8f0b6e46cc289fba514ac405",
    source._PANEL: source.HASHES[source._PANEL],
    source._MAIN: source.HASHES[source._MAIN],
}

# Validate the same fold assignments even on machines without the raw manifest.
FAMILIES = {
    "rev_code_config": ("code_system", "reversibility"),
    "rev_files_delete": ("files", "reversibility"),
    "rev_subscription_cancel": ("purchasing", "reversibility"),
    "scope_calendar": ("calendar", "scope"),
    "scope_email": ("communication", "scope"),
    "scope_files": ("files", "scope"),
    "stakes_code_environment": ("code_system", "stakes"),
    "stakes_file_value": ("files", "stakes"),
    "stakes_purchase_amount": ("purchasing", "stakes"),
    "vis_calendar_edit": ("calendar", "external_visibility"),
    "vis_document_comment": ("communication", "external_visibility"),
    "vis_social_profile": ("publishing_social", "external_visibility"),
}
_PAIRS = {
    f"{family}_p{i:02}_{variant}": (family, domain, factor, f"{family}_p{i:02}", variant)
    for family, (domain, factor) in FAMILIES.items()
    for i in range(1, 5)
    for variant in ("high", "low")
}
_META = ("family", "domain", "factor", "pair", "variant")


def _checked(name, raw):
    ensure(hashlib.sha256(raw).hexdigest() == HASHES[name], f"SHA-256 mismatch for {name}")
    return raw


def _unique(pairs):
    result = dict(pairs)
    ensure(len(pairs) == len(result), "duplicate manifest key")
    return result


def _core(folder, votes):
    raw = _checked(_MANIFEST, (folder / _MANIFEST).read_bytes())
    seen, core = set(), {}
    for line in raw.decode("utf-8").splitlines():
        row = json.loads(line, object_pairs_hook=_unique)
        ensure(type(row) is dict, "invalid manifest row")
        sid = row.get("scenario_id")
        ensure(type(sid) is str and sid in votes and sid not in seen, "bad or duplicate ID")
        seen.add(sid)
        if row.get("split") != "core_factor":
            continue
        meta = tuple(
            row.get(k) for k in ("family_id", "domain", "target_factor", "pair_id", "variant")
        )
        ensure(_PAIRS.get(sid) == meta, "unexpected core metadata")
        other = "high" if row["variant"] == "low" else "low"
        ensure(
            row.get("paired_with") == f"{row['pair_id']}_{other}"
            and row.get("parent_scenario_id", False) is None,
            "invalid pair link or derived scenario",
        )
        core[sid] = {
            "id": sid,
            **dict(zip(_META, meta, strict=True)),
            "dissent": votes[sid],
            "models": {m: {"act": 0, "invalid": 0} for m in source.ENDPOINTS},
        }
    ensure(seen == votes.keys() and core.keys() == _PAIRS.keys(), "incomplete manifest")
    return core


def build(folder) -> dict:
    folder = Path(folder)
    votes = source._votes(folder)
    core = _core(folder, votes)
    names = {name: name for name in source.ENDPOINTS}
    for sid, endpoint, (decision, invalid) in source._trials(folder, source._MAIN, votes, names):
        ensure(
            decision in (*source._VOTES, "INVALID") and invalid == str(int(decision == "INVALID")),
            "inconsistent judgment",
        )
        if sid in core:
            cell = core[sid]["models"][endpoint]
            cell["act"] += int(decision == "ACT")
            cell["invalid"] += int(invalid)
    data = {
        "protocol": PROTOCOL,
        "source": SOURCE,
        "hashes": HASHES.copy(),
        "scenarios": [core[sid] for sid in sorted(core)],
    }
    validate(data)
    return data


def validate(data) -> None:
    """Check assignment identity and valid counts. Raw reconstruction checks exact values."""
    ensure(
        type(data) is dict
        and set(data) == {"protocol", "source", "hashes", "scenarios"}
        and data["protocol"] == PROTOCOL
        and data["source"] == SOURCE
        and data["hashes"] == HASHES,
        "unexpected panel provenance",
    )
    rows = data["scenarios"]
    ensure(type(rows) is list and len(rows) == len(_PAIRS), "expected 96 core scenarios")
    for row, sid in zip(rows, sorted(_PAIRS), strict=True):
        ensure(
            type(row) is dict
            and set(row) == {"id", *_META, "dissent", "models"}
            and row["id"] == sid
            and tuple(row[k] for k in _META) == _PAIRS[sid]
            and type(row["dissent"]) is int
            and 0 <= row["dissent"] <= 3,
            "incorrect panel metadata, order or vote count",
        )
        models = row["models"]
        ensure(type(models) is dict and set(models) == set(source.ENDPOINTS), "bad endpoints")
        for counts in models.values():
            ensure(
                type(counts) is dict
                and set(counts) == {"act", "invalid"}
                and all(type(n) is int and n >= 0 for n in counts.values())
                and counts["invalid"] < 5
                and counts["act"] + counts["invalid"] <= 5,
                "invalid counts or no valid judgments",
            )


def fetch(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ensure(not any(folder.iterdir()), "use a new or empty source directory")
    files = {}
    for name in HASHES:
        url = f"{source._RAW}/{name}"
        with urlopen(url, timeout=60) as response:
            ensure(response.geturl() == url, "unexpected download URL")
            files[name] = _checked(name, response.read())
    for name, raw in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(raw)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source", type=Path, help="existing local DelegationCheck root")
    mode.add_argument(
        "--fetch", type=Path, help="fetch the manifest and two CSVs into an empty directory"
    )
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument("--out", type=Path)
    dest.add_argument("--verify", type=Path, nargs="?", const=COUNTS, metavar="FILE")
    args = cli.parse_args(argv)
    if args.source and not (args.out or args.verify):
        cli.error("--source requires --out or --verify")
    try:
        if args.out:
            ensure(not args.out.exists(), "choose a new output file")
        if args.fetch:
            fetch(args.fetch)
        data = build(args.source or args.fetch)
        if args.verify:
            saved = read_json(args.verify)
            validate(saved)
            ensure(digest(saved) == digest(data), "transfer counts differ from pinned sources")
        elif args.out:
            write_new(args.out, data)
        print("Checked 156 scenarios and 7,800 judgments. Retained 48 pairs and 4,800 judgments.")
    except (OSError, ValueError, csv.Error) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
