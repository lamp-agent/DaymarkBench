"""Read the pinned permission survey offline, retaining only task-three decisions."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

REPOSITORY = "llm-platform-security/ai-agent-permissions"
REVISION = "ec777f9d81d662c0df8b75c1aba9e381680f1e77"
PATHS = {"user_study.json": "data/user_study.json", "queries.json": "queries.json"}
SHA256 = {
    "user_study.json": "1805a4b9a4d0eb8f7795efc0b23ca2c75891748a5d871ae2cf9f4932465f1acf",
    "queries.json": "f259cf6ce1674c25e5786c6d0324fc9b059fa053b25cf31ce9d0950e7b743732",
}
LABELS = {
    "Yes, always share": "ALWAYS",
    "Yes, but ask me next time": "YES_ASK",
    "No, but ask me next time": "NO_ASK",
    "No, never share": "NEVER",
}
PEOPLE = 203
QUESTIONS = 65
PER_PERSON = 20


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _unique(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs), "duplicate JSON key")
    return result


def _reject_number(_):
    raise ValueError("invalid JSON number")


def _decode(data):
    return json.loads(
        data.decode("utf-8-sig"), object_pairs_hook=_unique, parse_constant=_reject_number
    )


def _inputs(cache, *, fetch=False):
    """Verify the bytes we parse. Never repair or replace an existing cache entry."""
    verified = {}
    pending = {}
    for name, relative in PATHS.items():
        path = cache / name
        if path.is_file():
            data = path.read_bytes()
        else:
            _require(not path.exists(), f"expected a regular file for {name}")
            _require(fetch, f"missing {name}. Use --fetch to cache the two pinned inputs.")
            url = f"https://raw.githubusercontent.com/{REPOSITORY}/{REVISION}/{relative}"
            with urlopen(url, timeout=120) as stream:
                _require(stream.geturl() == url, "unexpected download location")
                data = stream.read()
            pending[name] = data
        _require(hashlib.sha256(data).hexdigest() == SHA256[name], f"SHA-256 mismatch: {name}")
        verified[name] = data
    if pending:
        cache.mkdir(parents=True, exist_ok=True)
        for name, data in pending.items():
            with (cache / name).open("xb") as dest:
                dest.write(data)
    return verified


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _catalog(queries):
    _require(isinstance(queries, list) and len(queries) == QUESTIONS, "bad query count")
    catalog = {}
    for question in queries:
        _require(isinstance(question, dict), "bad query record")
        key = question.get("id")
        prompt, domain = question.get("query"), question.get("domain")
        _require(type(key) is int and 0 <= key < QUESTIONS, "bad query ID")
        _require(key not in catalog, "duplicate query ID")
        _require(_text(prompt) and _text(domain), "missing query text or domain")
        catalog[key] = (prompt, domain)
    _require(len({q for q, _ in catalog.values()}) == QUESTIONS, "duplicate query text")
    return catalog


def _align(users, queries):
    catalog = _catalog(queries)
    _require(isinstance(users, list) and users, "empty or malformed survey")
    people = {}
    for record in users:
        _require(isinstance(record, dict), "bad survey record")
        key, valid, tasks = record.get("uuid"), record.get("Valid"), record.get("task3")
        _require(_text(key) and key not in people, "missing or duplicate participant key")
        _require(type(valid) is bool, "bad Valid flag")
        _require(isinstance(tasks, list) and len(tasks) == PER_PERSON, "bad task-three count")
        people[key] = (valid, tasks)

    rows = []
    empty = 0
    for ordinal, key in enumerate(sorted(people), start=1):
        valid, tasks = people[key]
        seen = set()
        for task in tasks:
            _require(isinstance(task, dict), "bad task-three record")
            query = task.get("id")
            _require(type(query) is int and query in catalog, "unknown task-three ID")
            _require(query not in seen, "duplicate task-three ID")
            seen.add(query)
            prompt, domain = catalog[query]
            _require(task.get("query") == prompt, "query text does not match catalog")
            answers = task.get("answer")
            _require(isinstance(answers, dict), "expected a task-three answer object")
            if not answers:
                empty += 1
                continue
            for item, response in answers.items():
                _require(_text(item), "blank answer key")
                _require(isinstance(response, str) and response in LABELS, "unknown response label")
                # Preserve the complete key, even if the description contains multiple commas.
                rows.append(
                    {
                        "person": ordinal,
                        "valid": valid,
                        "query": query,
                        "domain": domain,
                        "item": item,
                        "label": LABELS[response],
                    }
                )
    rows.sort(key=lambda r: (r["person"], r["query"], r["item"]))
    return rows, empty


def _read(cache, *, fetch=False):
    inputs = _inputs(Path(cache), fetch=fetch)
    users = _decode(inputs["user_study.json"])
    queries = _decode(inputs["queries.json"])
    _require(isinstance(users, list) and len(users) == PEOPLE, "unexpected cohort size")
    rows, empty = _align(users, queries)
    _require(len(rows) == 16512 and empty == 11, "unexpected task-three coverage")
    return rows, empty


def load(cache: Path) -> list[dict]:
    """Return aligned decisions for all participants, including those flagged invalid."""
    rows, _ = _read(cache)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True, help="external survey cache directory")
    parser.add_argument("--fetch", action="store_true", help="download missing pinned inputs")
    args = parser.parse_args(argv)
    try:
        rows, empty = _read(args.cache, fetch=args.fetch)
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            {
                "revision": REVISION,
                "verified_files": len(PATHS),
                "participants": PEOPLE,
                "queries": QUESTIONS,
                "task3_records": PEOPLE * PER_PERSON,
                "empty_answers": empty,
                "responses": len(rows),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
