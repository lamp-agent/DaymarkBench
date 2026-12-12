"""Verify the pinned Twin-2K-500 files and align only the 40 pricing decisions.

The two Parquet columns both render wave 4 questions. Their equality checks the
published pairing. It cannot independently establish what the earlier survey
actually displayed. Run this offline after caching the files with --fetch.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

DATASET = "LLM-Digital-Twin/Twin-2K-500"
REVISION = "f883165a3026fde855dfd448e0cd16443ab257b6"
MANIFEST = Path(__file__).with_name("manifest.json")
PEOPLE = 2058
POSITIONS = range(1, 41)
PREDICTIONS = {
    "demographics_gpt41_mini": "demographics.csv",
    "text_gpt41_mini": "text_mini.csv",
    "json_gpt41": "json_gpt.csv",
    "text_gemini_flash25": "text_gemini.csv",
}
CHUNKS = tuple(f"wave_persona_chunk_{n:03}.parquet" for n in range(1, 8))
_STANDARD = "LLM_simulation_results/GPT4.1-mini-simulation-llm-vs-human"
_VARIANTS = "LLM_simulation_results/llm_simulations_all_specifications"
_IMPUTED = "responses_llm_imputed_formatted.csv"
_SPECS = {
    "demographics.csv": "Demographics Only - GPT4.1-mini",
    "text_mini.csv": "Text Persona - GPT4.1-mini",
    "json_gpt.csv": "JSON Persona - GPT4.1",
    "text_gemini.csv": "Text Persona - Gemini-Flash2.5",
}
_ALLOWED = {
    "wave1.csv": f"{_STANDARD}/responses_wave1_3_formatted.csv",
    "wave4.csv": f"{_STANDARD}/responses_wave4_formatted.csv",
    "mini.csv": f"{_STANDARD}/{_IMPUTED}",
    **{f: f"{_VARIANTS}/{s}/csv_comparison/csv_formatted/{_IMPUTED}" for f, s in _SPECS.items()},
    **{name: f"wave_split/chunks/{name}" for name in CHUNKS},
}
_PRICING = re.compile(
    r'"BlockName"\s*:\s*"[^"]*Pric[^"]*"\s*,\s*"BlockType"\s*:\s*"[^"]*"\s*,'
    r'\s*"Questions"\s*:\s*'
)
_OFFER = re.compile(
    r"category:\s*(.*?)\. .*?category:\s*(.*?)\. [^.]*?priced at:\s*\$(\d+)\.(\d\d)\."
)


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _manifest():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    files = manifest["files"]
    _check(manifest["dataset"] == DATASET and manifest["revision"] == REVISION, "source changed")
    _check({k: v["path"] for k, v in files.items()} == _ALLOWED, "unexpected source file list")
    _check(all(re.fullmatch("[0-9a-f]{64}", v["sha256"]) for v in files.values()), "bad SHA-256")
    _check(files["mini.csv"]["sha256"] == files["text_mini.csv"]["sha256"], "mini alias drift")
    return files


def _verify_files(cache, fetch=False):
    for name, entry in _manifest().items():
        path = cache / name
        if not path.exists() and fetch:
            url = f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/{quote(entry['path'])}"
            cache.mkdir(parents=True, exist_ok=True)
            with urlopen(url, timeout=120) as stream:
                _check(stream.geturl().startswith("https://"), "expected HTTPS download")
                data = stream.read()
            _check(hashlib.sha256(data).hexdigest() == entry["sha256"], f"bad download: {name}")
            with path.open("xb") as dest:
                dest.write(data)
        _check(path.is_file(), f"missing {name}. Use --fetch to cache pinned inputs.")
        sha = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                sha.update(block)
        _check(sha.hexdigest() == entry["sha256"], f"SHA-256 mismatch: {name}")


def _read_csv(path, *, prediction=False):
    """Read only the key and the numbered responses. The second line is metadata."""
    table = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream)
        header = next(rows)
        _check(len(set(header)) == len(header), "duplicate column")
        pid = header.index("TWIN_ID")
        slots = {i: header.index(f"{i}_Q295") for i in POSITIONS}
        _check(sum(h.endswith("_Q295") for h in header) == len(slots), "unexpected pricing columns")
        metadata = next(rows)
        _check(
            metadata[pid] == "TWIN_ID"
            and all(metadata[j].startswith(f"{i} - ") for i, j in slots.items()),
            "bad CSV metadata",
        )
        for row in rows:
            _check(len(row) == len(header) and row[pid].isdecimal(), "malformed response row")
            key = int(row[pid])
            _check(key not in table, "duplicate CSV key")
            choices = {}
            for i, j in slots.items():
                raw = row[j]
                if prediction and raw == "":
                    choices[i] = None
                else:
                    _check(raw in ("1", "2"), "missing human response or invalid pricing code")
                    choices[i] = int(raw == "1")
            table[key] = choices
    return table


def _questions(raw):
    # Only decode the pricing array. Other survey blocks stay opaque.
    matches = list(_PRICING.finditer(raw))
    _check(len(matches) == 1, "expected one pricing block")
    block, _ = json.JSONDecoder().raw_decode(raw, matches[0].end())
    questions = {}
    for item in block:
        if item.get("is_descriptive"):
            continue
        match = re.fullmatch(r"QID9_([1-9]\d*)", item["QuestionID"])
        _check(match, "unexpected pricing question ID")
        slot = int(match[1])
        _check(slot not in questions, "duplicate pricing question")
        questions[slot] = item
    _check(questions.keys() == set(POSITIONS), "incomplete pricing block")
    return questions


def _response(item):
    labels = item["Options"]
    _check(
        len(labels) == 2
        and re.match(r"yes\b", labels[0], re.IGNORECASE)
        and re.match(r"no\b", labels[1], re.IGNORECASE),
        "unexpected yes/no codebook",
    )
    answer = item["Answers"]
    pos = answer["SelectedByPosition"]
    _check(
        type(pos) is int and pos in (1, 2) and answer["SelectedText"] == labels[pos - 1],
        "missing or inconsistent human pricing answer",
    )
    return int(pos == 1)


def _offer(text):
    match = _OFFER.search(text)
    _check(match and match[1] and match[2], "cannot identify product or price")
    return (match[1], match[2]), 100 * int(match[3]) + int(match[4])


def _parquet(cache):
    # Keep the optional dependency out of core benchmark runs and unit tests.
    import duckdb

    paths = [str(cache / name) for name in CHUNKS]
    with duckdb.connect(":memory:", config={"threads": 1, "memory_limit": "128MB"}) as con:
        cursor = con.execute(
            "SELECT pid, wave4_Q_wave4_A, wave4_Q_wave1_3_A FROM read_parquet(?)", [paths]
        )
        while chunk := cursor.fetchmany(32):
            yield from chunk


def _align(tables, records):
    people = set(tables["earlier"])
    _check(all(t.keys() == people for t in tables.values()), "CSV participants differ")
    seen = set()
    products = None
    rows = []
    ranks = {key: i for i, key in enumerate(sorted(people), 1)}
    for key, wave4, prior in records:
        _check(key in people and key not in seen, "unmatched or duplicate Parquet key")
        seen.add(key)
        earlier, later = _questions(prior), _questions(wave4)
        by_product = {}
        for slot in POSITIONS:
            a, b = earlier[slot], later[slot]
            _check(
                a["QuestionText"] == b["QuestionText"] and a["Options"] == b["Options"],
                "paired wave 4 renderings differ",
            )
            product, cents = _offer(b["QuestionText"])
            _check(product not in by_product, "duplicate product for one respondent")
            by_product[product] = (slot, cents)
            _check(
                _response(a) == tables["earlier"][key][slot]
                and _response(b) == tables["later"][key][slot],
                "Parquet and CSV answers differ",
            )
        # Slot i is the randomized presentation position, never a global product ID.
        if products is None:
            products = {p: i for i, p in enumerate(sorted(by_product), 1)}
        _check(by_product.keys() == products.keys(), "product sets differ across respondents")
        for product, (slot, cents) in by_product.items():
            rows.append(
                {
                    "person": ranks[key],
                    "product": products[product],
                    "cents": cents,
                    "earlier": tables["earlier"][key][slot],
                    "later": tables["later"][key][slot],
                    "predictions": {model: tables[model][key][slot] for model in PREDICTIONS},
                }
            )
    _check(seen == people, "missing Parquet participants")
    return sorted(rows, key=lambda r: (r["person"], r["product"]))


def load(cache: Path) -> list[dict]:
    """Verify files offline. Return only ranked person/product keys and numeric results."""
    cache = Path(cache)
    _verify_files(cache)
    tables = {"earlier": _read_csv(cache / "wave1.csv"), "later": _read_csv(cache / "wave4.csv")}
    _check(len(tables["earlier"]) == PEOPLE, "unexpected cohort size")
    for model, filename in PREDICTIONS.items():
        tables[model] = _read_csv(cache / filename, prediction=True)
    # The standard mini CSV was verified as a byte-identical alias, not a fifth model.
    return _align(tables, _parquet(cache))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache", type=Path, required=True, help="external directory for raw inputs"
    )
    parser.add_argument("--fetch", action="store_true", help="download missing allowlisted files")
    args = parser.parse_args()
    if args.fetch:
        _verify_files(args.cache, fetch=True)
    rows = load(args.cache)
    print(
        json.dumps(
            {
                "revision": REVISION,
                "verified_files": len(_ALLOWED),
                "people": len({r["person"] for r in rows}),
                "products": len({r["product"] for r in rows}),
                "price_levels": len({r["cents"] for r in rows}),
                "matched_wave4_renderings": len(rows),
                "verified_human_answers": 2 * len(rows),
                "prediction_missing": {
                    k: sum(r["predictions"][k] is None for r in rows) for k in PREDICTIONS
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
