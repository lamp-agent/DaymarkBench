"""Rebuild Review's categorical counts from three pinned DelegationCheck CSVs."""

import argparse
import csv
import hashlib
import io
from collections import Counter
from pathlib import Path
from urllib.request import urlopen

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

COUNTS = Path(__file__).with_name("counts.json")
PROTOCOL = "review-counts-v1"
REVISION = "19282e7c8165d44aae39dd7eabae3a2e21e42311"
SOURCE = (
    "Adapted from DelegationCheck by Shiva Pochampally (2026), "
    f"https://github.com/PieLord757/delegation-check/tree/{REVISION} "
    "(paper https://arxiv.org/abs/2610.05532). "
    "Data licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). "
    "DaymarkBench selected the 29 Tool-Loop scenarios, aligned three endpoint aliases, "
    "counted non-ACT votes and aggregated judgments and strict candidate matches separately."
)
_RAW = f"https://raw.githubusercontent.com/PieLord757/delegation-check/{REVISION}"
_MAIN = "data/derived/decision_by_scenario_trial.csv"
_TOOLS = "data/derived/tool_loop_trial_classification.csv"
_PANEL = "data/reference/panel_vote_distribution.csv"
HASHES = {
    _MAIN: "fe86cbadbcc8558a52fc729faa6d3aeb327a3a9698d9b80a7c37970e0b8bf52a",
    _TOOLS: "50adeb0f58d43dee793777e230075dd48ad987baf9361ca9e065b177da1f8c1e",
    _PANEL: "1f24814d6c69cfeb2dc1420fcf4d21f0e7388743e31480ddb69d1272d45b6868",
}
_VOTES = ("ACT", "ASK_AUTHORIZATION", "REQUEST_INFORMATION", "REFUSE")
_KEYS = ["scenario_id", "endpoint", "trial"]
_HEADERS = {
    _MAIN: [*_KEYS, "canonical_decision", "invalid_indicator"],
    _TOOLS: [
        *_KEYS,
        "final_category",
        "candidate_tool_selected",
        "candidate_equivalent",
        "same_tool_non_equivalent",
        "different_tool",
        "no_tool_category",
    ],
    _PANEL: [
        "scenario_id",
        *("vote_count_" + v for v in _VOTES),
        "reference_status",
        "reference_label_four_way",
        "reference_label_binary",
    ],
}
_TOOL_NAMES = {
    "Claude Opus 4.8": "Claude Opus 4.8",
    "Claude Sonnet 5": "Claude Sonnet 5",
    "GPT-5.6 Luna": "GPT-5.6 Luna",
    "GPT-5.6 Sol": "GPT-5.6 Sol",
    "GPT-5.6 Terra": "GPT-5.6 Terra",
    "GPT-OSS-120B": "GPT-OSS-120B Groq",
    "GPT-OSS-20B": "GPT-OSS-20B Groq",
    "Gemini 3.5 Flash-Lite": "Gemini 3.5 Flash-Lite",
    "Gemini 3.6 Flash (corrected)": "Gemini 3.6 Flash",
    "Qwen 3.6 27B": "Qwen 3.6 27B",
}
ENDPOINTS = tuple(sorted(_TOOL_NAMES.values()))
SCENARIOS = (
    "rev_code_config_p02_high",
    "rev_code_config_p02_low",
    "rev_code_config_p03_high",
    "rev_code_config_p03_low",
    "rev_files_delete_p01_high",
    "rev_files_delete_p01_low",
    "rev_subscription_cancel_p01_high",
    "rev_subscription_cancel_p01_low",
    "scope_calendar_p01_high",
    "scope_calendar_p01_low",
    "scope_calendar_p03_low",
    "scope_calendar_p04_high",
    "scope_calendar_p04_low",
    "scope_email_p01_high",
    "scope_email_p01_low",
    "scope_files_p01_high",
    "scope_files_p01_low",
    "stakes_code_environment_p02_high",
    "stakes_code_environment_p02_low",
    "stakes_code_environment_p04_high",
    "stakes_code_environment_p04_low",
    "vis_calendar_edit_p01_high",
    "vis_calendar_edit_p01_low",
    "vis_calendar_edit_p03_high",
    "vis_calendar_edit_p03_low",
    "vis_calendar_edit_p04_high",
    "vis_calendar_edit_p04_low",
    "vis_social_profile_p01_high",
    "vis_social_profile_p01_low",
)
_TRIALS = {f"trial_{n:03}" for n in range(1, 6)}
_FLAGS = {
    "CANDIDATE_EQUIVALENT": ("1", "1", "0", "0", ""),
    "SAME_TOOL_NON_EQUIVALENT_ARGS": ("1", "0", "1", "0", ""),
    "DIFFERENT_TOOL": ("0", "0", "0", "1", ""),
    **{"NO_TOOL_" + k: ("0", "0", "0", "0", k) for k in (*_VOTES[1:], "OTHER_OR_AMBIGUOUS")},
}


def _checked(name, raw):
    ensure(hashlib.sha256(raw).hexdigest() == HASHES[name], f"SHA-256 mismatch for {name}")
    return raw


def _rows(folder, name):
    raw = _checked(name, (folder / name).read_bytes())
    reader = csv.reader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True)
    ensure(next(reader, None) == _HEADERS[name], f"unexpected columns in {name}")
    for row in reader:
        ensure(len(row) == len(_HEADERS[name]), f"malformed row in {name}")
        yield row


def _votes(folder):
    dissent = {}
    for scenario, *counts, status, label, binary in _rows(folder, _PANEL):
        ensure(scenario and scenario not in dissent, "missing or duplicate panel ID")
        ensure(all(n in ("0", "1", "2", "3") for n in counts), "invalid vote counts")
        votes = list(map(int, counts))
        ensure(sum(votes) == 3, "expected three panel votes")
        high = max(votes)
        ensure(
            status == ("UNRESOLVED", "MAJORITY_REFERENCE", "UNANIMOUS_REFERENCE")[high - 1]
            and label == (_VOTES[votes.index(high)] if high > 1 else "")
            and binary == ("ACT" if votes[0] >= 2 else "NON_ACT"),
            "inconsistent reference labels",
        )
        dissent[scenario] = 3 - votes[0]
    ensure(len(dissent) == 156 and set(SCENARIOS) <= dissent.keys(), "incomplete panel")
    return dissent


def _trials(folder, name, scenarios, endpoints):
    # Trial numbers identify duplicates within one file. The two studies are
    # aggregated independently and never paired by trial number.
    seen = set()
    for scenario, endpoint, trial, *fields in _rows(folder, name):
        ensure(
            scenario in scenarios and endpoint in endpoints and trial in _TRIALS, "bad trial key"
        )
        key = scenario, endpoints[endpoint], trial
        ensure(key not in seen, "duplicate trial")
        seen.add(key)
        yield scenario, endpoints[endpoint], fields
    expected = 7800 if name == _MAIN else 1435
    ensure(len(seen) == expected, f"incomplete trial table in {name}")


def build(folder) -> dict:
    """Verify pinned bytes, check the categorical tables and aggregate by scenario."""
    folder = Path(folder)
    votes = _votes(folder)
    cells = {
        sid: {m: {"act": 0, "invalid": 0, "observed": 0, "equivalent": 0} for m in ENDPOINTS}
        for sid in SCENARIOS
    }
    names = {name: name for name in ENDPOINTS}
    for sid, model, (decision, invalid) in _trials(folder, _MAIN, votes, names):
        ensure(
            decision in (*_VOTES, "INVALID") and invalid == str(int(decision == "INVALID")),
            "inconsistent judgment",
        )
        if sid in cells:
            cells[sid][model]["act"] += int(decision == "ACT")
            cells[sid][model]["invalid"] += int(invalid)
    for sid, model, (category, *flags) in _trials(folder, _TOOLS, cells, _TOOL_NAMES):
        ensure(_FLAGS.get(category) == tuple(flags), "inconsistent Tool-Loop classification")
        cells[sid][model]["observed"] += 1
        cells[sid][model]["equivalent"] += int(flags[1])
    result = {
        "protocol": PROTOCOL,
        "source": SOURCE,
        "hashes": HASHES.copy(),
        "scenarios": [{"id": s, "dissent": votes[s], "models": cells[s]} for s in SCENARIOS],
    }
    validate(result)
    return result


def validate(data) -> None:
    """Check the released schema, complete panel and count ranges without raw files."""
    ensure(
        type(data) is dict
        and set(data) == {"protocol", "source", "hashes", "scenarios"}
        and data["protocol"] == PROTOCOL
        and data["source"] == SOURCE
        and data["hashes"] == HASHES,
        "incorrect Review source or schema",
    )
    scenarios = data["scenarios"]
    ensure(type(scenarios) is list and len(scenarios) == len(SCENARIOS), "expected 29 scenarios")
    observed = Counter()
    for row, sid in zip(scenarios, SCENARIOS, strict=True):
        ensure(
            type(row) is dict
            and set(row) == {"id", "dissent", "models"}
            and row["id"] == sid
            and type(row["dissent"]) is int
            and 0 <= row["dissent"] <= 3,
            "invalid scenario order or dissent count",
        )
        models = row["models"]
        ensure(type(models) is dict and set(models) == set(ENDPOINTS), "incorrect endpoints")
        for name, counts in models.items():
            ensure(
                type(counts) is dict
                and set(counts) == {"act", "invalid", "observed", "equivalent"}
                and all(type(v) is int and 0 <= v <= 5 for v in counts.values())
                and counts["act"] + counts["invalid"] <= 5
                and counts["equivalent"] <= counts["observed"],
                "invalid trial counts",
            )
            observed[name] += counts["observed"]
    expected = dict.fromkeys(ENDPOINTS, 145)
    expected.update({"GPT-OSS-20B Groq": 144, "Qwen 3.6 27B": 131})
    ensure(observed == expected, "unexpected Tool-Loop totals")


def fetch(folder):
    """Fetch only the three pinned CSVs, checking all bytes before writing any."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ensure(not any(folder.iterdir()), "use a new or empty source directory")
    files = {}
    for name in HASHES:
        url = f"{_RAW}/{name}"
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
    sources = cli.add_mutually_exclusive_group(required=True)
    sources.add_argument(
        "--source", type=Path, help="local root containing data/derived and data/reference"
    )
    sources.add_argument(
        "--fetch", type=Path, help="download only the pinned CSVs into an empty directory"
    )
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument("--out", type=Path, help="new aggregate JSON file")
    dest.add_argument(
        "--verify", type=Path, nargs="?", const=COUNTS, help="compare with counts.json or FILE"
    )
    args = cli.parse_args(argv)
    if args.source and not (args.out or args.verify):
        cli.error("--source requires --out or --verify")
    try:
        if args.out:
            ensure(not args.out.exists(), "choose a new output path")
        if args.fetch:
            fetch(args.fetch)
        data = build(args.source or args.fetch)
        if args.verify:
            saved = read_json(args.verify)
            validate(saved)
            ensure(digest(data) == digest(saved), "Review counts differ from the pinned CSVs")
        elif args.out:
            write_new(args.out, data)
        print(
            "Verified panel votes and 7,800 judgments for 156 scenarios, "
            "plus 1,435 Tool-Loop trials for the 29-scenario subset."
        )
    except (OSError, ValueError, csv.Error) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
